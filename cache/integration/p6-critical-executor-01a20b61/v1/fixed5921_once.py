"""ONE authorized fixed PID metadata read using existing public helpers."""
import hashlib
import json
import sys
from pathlib import Path
import importlib.util

C = Path('C:/Users/NSDAA/CRYPTO')
A = Path(__file__).resolve().parent
CASE = C / '.cache/integration/p6-core-portal-12ff-custody-01a20b61'
OUT = A / 'fixed5921-observation'

def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module

h = load(CASE / 'v5-distinct-current-recovery/dispose_once.py', 'fixed5921_existing_host')
binding, tool, contract = h.bound_tool()
q = h.load(C / '_wf/claude-85437152/qualify.py', 'fixed5921_existing_q')
before = q.receipt.ident(h.SOURCE)
tool_before = q.receipt.ident(tool)
h.require(before['head'] == h.HEAD and not before['status_porcelain'], 'INCIDENT_SOURCE')
h.require(tool_before['head'] == binding['TOOL_HEAD'] and not tool_before['status_porcelain'], 'TOOL_SOURCE')
h.require(not OUT.exists(), 'ONE_READ_ALREADY_CONSUMED')
OUT.mkdir()
q.receipt.write_json(OUT / 'ROOT-ONE.json', {
    'action': 'ONE_FIXED5921_BIRTH35926145_PUBLIC_PROC_READ_ONLY',
    'authority': 'Root delegated existing user authority; 2026-11-25 explicit fixed-PID read',
    'target': 'test', 'no_effects': True, 'no_retry': True,
    'unknown_present_without_association': 'HOLD',
})
q.receipt.write_json(OUT / 'source-before.json', before)
q.receipt.write_json(OUT / 'tool-source-before.json', tool_before)
gate = h.load(tool / 'scripts/linux_gate.py', 'fixed5921_actual_gate')
link = gate.RouterLink.default('test')
h.require(link.target.name == 'test' and link.target.host == 'root@172.31.0.3', 'P6_TARGET')
probe = (CASE / 'v3-current-case-disposition/native_readonly_probe.py').read_bytes()
h.require(hashlib.sha256(probe).hexdigest() == '5eb91d8d67a9bb1b87960ad780378aeeaf7ee40390b2938d43b310256b7fca9f', 'PROBE_SOURCE')
verifier = (CASE / 'v3-current-case-disposition/native_witness.py').read_text(encoding='utf-8')
primitive = (CASE / 'v2-carried-read-deadline/original_namespace_source.txt').read_text(encoding='utf-8')
boot_module = h.load(CASE / 'v2-carried-read-deadline/native_binding.py', 'fixed5921_boot_helper')
import inspect
boot_source = inspect.getsource(boot_module.boot_id)
started = gate.source_clock(h.SOURCE).now_utc().isoformat()
code = 3
try:
    witness = gate.check_target(link, OUT, process_witness=True)
    q.receipt.write_json(OUT / 'same-call-target-witness.json', witness)
    program = ('from __future__ import annotations\n' + primitive
        + '\nimport json,sys,types,os,time,re\nfrom typing import Any\n'
        + boot_source + '\nSOURCES=' + repr({'probe': probe.decode('utf-8'), 'verifier': verifier})
        + '\nmods={}\nfor key,source in SOURCES.items():\n'
        + ' m=types.ModuleType("fixed5921_"+key);sys.modules[m.__name__]=m\n'
        + ' exec(compile(source,"<existing-public-"+key+">","exec"),m.__dict__);mods[key]=m\n'
        + 'p=mods["probe"];v=mods["verifier"]\n'
        + 'witness=json.loads(' + repr(h.compact(witness)) + ')\n'
        + 'contract=json.loads(' + repr(h.compact(contract)) + ')\n'
        + '''p.require(sys.platform=='linux' and os.uname().machine=='aarch64' and os.uname().nodename=='trader-test' and sys.version_info[:3]==(3,14,8),'NATIVE_PROFILE')
p.require(os.getresuid()==os.getresgid()==(0,0,0),'ACTUAL_ROOT')
timer=p.begin_capture_timer()
try:
 def active():p.active(timer)
 active();boot=boot_id(p);ns=_native_namespace_view()
 rows=v.admitted_verifier_rows(witness,contract,boot,ns['mandatory'])
 wbefore=v.verifier_chain_snapshot(p,rows,active)
 active();own=p.observer_ancestry(timer)
 p.require(own['state']=='OBSERVED_AT_READ','OWN_ANCESTRY_INCOMPLETE')
 fd=directory=-1
 try:
  active();fd=os.pidfd_open(1);directory=os.open('/proc/1',p.DIRECTORY)
  init=p.process_from_held(1,fd,directory)
 finally:p.close_all((directory,fd),sys.exception())
 p.require(init['state']=='OBSERVED','OWN_PID1_UNOBSERVED')
 own_rows=[]
 for item in own['processes']+[init]:
  row={k:item[k] for k in ('pid','ppid','pgid','session','start_ticks')}
  row.update(uid=item['credentials']['Uid'],gid=item['credentials']['Gid']);own_rows.append(row)
 active();first=p.proc_record(5921);active()
 second=p.proc_record(5921);active()
 p.require(first==second,'FIXED_PROCESS_CHANGED_DURING_READ')
 own_after=v.verifier_chain_snapshot(p,own_rows,active)
 p.require(all(x['state']=='OBSERVED' for x in own_after),'OWN_ANCESTRY_CHANGED')
 wafter=v.verifier_chain_snapshot(p,rows,active)
 active();ns_after=_native_namespace_view();active()
 p.require(boot_id(p)==boot and ns_after==ns,'BOOT_NAMESPACE_CHANGED')
 active()
 result={'purpose':'FIXED5921_READ_ONLY','expected_birth':35926145,'boot_id':boot,'namespaces':ns,
 'fixed_process_before':first,'fixed_process_after':second,
 'expected_birth_state':('ABSENT_AT_READ' if first['state']=='ABSENT_AT_READ' else
  'PRESENT_SAME_BIRTH_UNASSOCIATED' if first.get('start_ticks')==35926145 else 'UNKNOWN_OR_DIFFERENT_BIRTH'),
 'own_observer_before':own_rows,'own_observer_after':own_after,'witness_before':wbefore,'witness_after':wafter,
 'effects':False}
finally:p.close_all((timer,),sys.exception())
print(p.canonical(result).decode('ascii'),flush=True)
''')
    compile(program, '<fixed5921-read>', 'exec')
    command, codec = h.transport(program.encode('utf-8'), gate.ROUTER_PYTHON)
    (OUT / 'native-program.py.txt').write_text(program, encoding='utf-8', newline='\n')
    q.receipt.write_json(OUT / 'command-metadata.json', {'chars':len(command), 'sha256':hashlib.sha256(program.encode()).hexdigest(), 'codec':codec})
    code, raw = link.remote(command, cwd=OUT, timeout_s=15, log=OUT / 'fixed5921.log')
    (OUT / 'stdout.txt').write_text(raw, encoding='utf-8', newline='\n')
    if code == 0:
        facts = json.loads(raw)
        q.receipt.write_json(OUT / 'facts.json', facts)
        print(json.dumps({'exit':code,'expected_birth_state':facts['expected_birth_state'],'fixed_process':facts['fixed_process_after']}))
    else:
        print(json.dumps({'exit':code,'read_result':'REFUSED','raw':str(OUT/'stdout.txt')}))
finally:
    after=q.receipt.ident(h.SOURCE);tool_after=q.receipt.ident(tool)
    q.receipt.write_json(OUT/'source-after.json',after)
    q.receipt.write_json(OUT/'tool-source-after.json',tool_after)
    record={'decision_consumed':True,'exit':code,'started_utc':started,
      'ended_utc':gate.source_clock(h.SOURCE).now_utc().isoformat(),
      'source_held':q.receipt.unchanged(before,after),'tool_source_held':q.receipt.unchanged(tool_before,tool_after)}
    q.receipt.write_json(OUT/'RESULT.json',record)
    print(json.dumps(record))
raise SystemExit(code)
