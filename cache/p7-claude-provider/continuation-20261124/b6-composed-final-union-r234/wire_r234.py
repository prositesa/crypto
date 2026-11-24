from pathlib import Path
import ast,hashlib,json,re,subprocess
P=Path(r'C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124');R=P/'b6-composed-final-union-r234';S=R/'shadow';R23=P/'b6-security-calls-union-r23/source';R4=P/'b6-special-scenarios-r4/source'
def read(root,rel):return (root/rel).read_text(encoding='utf-8')
def once(s,a,b):
 assert s.count(a)==1,(a,s.count(a));return s.replace(a,b)
def get(s,key):
 for n in ast.parse(s).body:
  if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and n.name==key:return n
  if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id==key for t in n.targets):return n
  if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id==key:return n
 raise KeyError(key)
def span(n):return min([n.lineno]+[x.lineno for x in getattr(n,'decorator_list',[])])-1,n.end_lineno
def sym(s,key):
 a,b=span(get(s,key));return ''.join(s.splitlines(keepends=True)[a:b])
def replace(s,key,fragment):
 a,b=span(get(s,key));lines=s.splitlines(keepends=True);return ''.join(lines[:a])+fragment.rstrip()+'\n'+''.join(lines[b:])
def write(rel,s):
 ast.parse(s,filename=rel);(S/rel).write_text(s,encoding='utf-8',newline='\n')
rel='tests/unit/deploy/test_brain_spawn_helper.py';s=read(S,rel);four=read(R4,rel)
native=sym(four,'native_composed_case');native=once(native,'def native_composed_case(fixture: _Fixture, scenario: str)','def _native_composed_security_case(fixture: _Fixture, scenario: str, public_canaries: dict[str, str])')
native=once(native,'_b6_stage_profile(scenario, table, observe)','_b6_stage_profile(scenario, table, observe, public_canaries=public_canaries)')
native=once(native,'            )\n    else:\n        if scenario == "S19":','            )\n        case = replace(case, public_canaries=dict(public_canaries))\n    else:\n        if scenario == "S19":')
native=once(native,'            charter=b"Synthetic B6 non-attested fixture charter",','            charter=b"Synthetic B6 non-attested fixture charter",\n            public_canaries=public_canaries,')
native=once(native,'    finish_read = finish_write = -1','    log_root = fixture.root / "logs"\n    log_root.mkdir(mode=0o700, exist_ok=True)\n    log_roles = ("runner", "proc-attacker") if scenario == "S16" else ("root", "attestd", "runner", "proc-attacker", *(("core-cancel",) if scenario == "S19" else ()))\n    log_fds: dict[str, int] = {}\n    finish_read = finish_write = -1')
native=once(native,'children: list[tuple[int, int, int, int, dict[str, object]]]','children: list[tuple[int, int, int, int, dict[str, object], int]]')
native=once(native,'    try:\n        finish_read, finish_write = os.pipe2(os.O_CLOEXEC)','    try:\n        for role in log_roles:\n            log_fds[role] = os.open(log_root / f"{scenario}-{role}.log", os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o600)\n        finish_read, finish_write = os.pipe2(os.O_CLOEXEC)')
assert native.count('runner = _b6_start_worker("runner", case, attest_listener, -1)')==2
native=native.replace('runner = _b6_start_worker("runner", case, attest_listener, -1)','runner = _b6_start_worker("runner", replace(case, log_fd=log_fds["runner"]), attest_listener, -1, release=False)')
native,n=re.subn(r'(?m)^([ ]*)children\.append\(runner\)$',lambda m:m[0]+'\n'+m[1]+'proc_probe = _b6_probe_runner(runner, case, attest_listener, children, log_fds["proc-attacker"])\n'+m[1]+'assert os.write(runner[3], b"G") == 1',native);assert n==2
native=once(native,'attester = _b6_start_worker("attestd", case, attest_listener, finish_read)','attester = _b6_start_worker("attestd", replace(case, log_fd=log_fds["attestd"]), attest_listener, finish_read)')
native=once(native,'core = _b6_start_worker("core-cancel", case, core_listener, -1)','core = _b6_start_worker("core-cancel", replace(case, log_fd=log_fds["core-cancel"]), core_listener, -1)')
native=once(native,'            data = json.loads(os.read(runner[2], 4096))\n            return {','            data = json.loads(os.read(runner[2], 8192))\n            result_read = data.pop("result_scan")\n            assert isinstance(result_read, dict)\n            measured_security = _b6_collect_security(public_canaries, proc_probe, None, [result_read], log_fds, children, root_logged=False)\n            return {')
native=once(native,'                "workers": [runner[4]],','                "workers": [runner[4]],\n                "security": measured_security,')
old='''        if isinstance(case, StatusCase):
            image = _b6_status_connection(case, connection, fixture, tree, observe)
        else:
            image = helper_connection(case, connection, fixture=fixture)
'''
new='''        with security.root_debug(log_fds["root"]):
            if isinstance(case, StatusCase):
                image = _b6_status_connection(case, connection, fixture, tree, observe)
            else:
                image = helper_connection(case, connection, fixture=fixture)
''';native=once(native,old,new)
native=once(native,'core_data = json.loads(os.read(core[2], 4096))','core_data = json.loads(os.read(core[2], 8192))')
native=once(native,'        runner_data = json.loads(os.read(runner[2], 4096))','        runner_data = json.loads(os.read(runner[2], 8192))\n        result_read = runner_data.pop("result_scan")\n        assert isinstance(result_read, dict)\n        result_reads = [result_read]\n        if core_data is not None:\n            core_read = core_data.pop("result_scan")\n            assert isinstance(core_read, dict)\n            result_reads.append(core_read)')
native=once(native,'            "workers": [child[4] for child in children],','            "workers": [child[4] for child in children if child[4]["role"] != "proc-attacker"],')
native=once(native,'        if isinstance(image, helper.SpawnFailedError):','        seen = None\n        if isinstance(image, helper.SpawnFailedError):')
native=once(native,'        return result\n','        result["security"] = _b6_collect_security(public_canaries, proc_probe, seen, result_reads, log_fds, children, root_logged=True)\n        return result\n')
start=native.index('        try:\n            _b6_close_owned(');end=native.index('        if failures:\n',start)
closing='''        for listener in (helper_listener, attest_listener, core_listener):
            if listener is not None:
                try:
                    listener.close()
                except BaseException as error:  # noqa: BLE001 -- Retire all owned listeners while preserving primary.
                    failures.append(error)
        try:
            custody._role_close((finish_read, finish_write, *log_fds.values(), *(fd for child in children for fd in child[1:4])))
        except BaseException as error:  # noqa: BLE001 -- All descriptor retirement attempts remain independent.
            failures.append(error)
'''
native=native[:start]+closing+native[end:]
s=replace(s,'_native_composed_security_case',native);write(rel,s)
# Root finite source changes only: retain actual Role22/P6 and lifetime outside these declarations.
rel='scripts/linux_si9_root_control.py';s=read(R23,rel);four=read(R4,rel)
for key in ['B6_FORMAT','B6_SCENARIOS','B6_UIDS']:
 s=replace(s,key,sym(four,key))
for key in ['_release_drop','_release_native_child']:
 old=sym(s,key);new=once(old,'        "brain-runner": (1131, 1131),','        "brain-runner": (1131, 1131),\n        "brain-core-cancel": (1001, 1001),')
 if key=='_release_drop':new=once(new,'{"build", "observe", "brain-attestd", "brain-runner"}','{"build", "observe", "brain-attestd", "brain-runner", "brain-core-cancel"}')
 s=replace(s,key,new)
s=replace(s,'_b6_worker_drop',sym(four,'_b6_worker_drop'))
export=sym(s,'_b6_export');four_export=sym(four,'_b6_export');sets=next(n.value for n in ast.walk(ast.parse(four_export)) if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='tests');newnames={"tests/unit/deploy/test_brain_spawn_helper.py" if isinstance(n,ast.Name) else ast.literal_eval(n) for n in sets.elts}|{'tests/unit/deploy/brain_security_controls.py'}
oldset=next(n.value for n in ast.walk(ast.parse(export)) if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='tests');oldtext=ast.get_source_segment(export,oldset);assert oldtext is not None
export=once(export,oldtext,'{\n        B6_FIXTURE,\n'+''.join('        '+repr(name)+',\n' for name in sorted(newnames) if name!='tests/unit/deploy/test_brain_spawn_helper.py')+'    }');s=replace(s,'_b6_export',export)
s=once(s,'_role_uid_preabsence(frozenset({1101, 1120, 1131}))','_role_uid_preabsence(frozenset({1001, 1101, 1120, 1131}))')
s=s.replace('Eighteen ordinary calls with public security controls; no whole-B6 or account acceptance.','All26 fixed cells with actual per-cell security observations; no B6 or account acceptance.')
pin=hashlib.sha256((S/'tests/unit/deploy/test_brain_spawn_helper.py').read_bytes()).hexdigest();s=replace(s,'B6_FIXTURE_SHA256',f'B6_FIXTURE_SHA256 = "{pin}"');write(rel,s)
# Correct the constructor/session finalizer ordering around the new wait.
p=S/'tests/unit/deploy/brain_special_process.py';s=p.read_text();s=once(s,'    await security.guarded_ready(ready)\n    try:\n        async with asyncio.timeout','    try:\n        await security.guarded_ready(ready)\n        async with asyncio.timeout');p.write_text(s,encoding='utf-8',newline='\n')
# Copy the independently prepared exact Gate2 source without changing its frozen packet.
gate_manifest=json.loads((R/'gate-hook/MANIFEST.json').read_text())
for rel in ['scripts/linux_gate.py','tests/unit/scaffold/test_linux_gate_brain_composed.py']:
 data=(R/'gate-hook/source'/rel).read_bytes();p=S/rel;p.write_bytes(data)
# Four actual IMAGE hash consumers: only the physical helper pin changes.
old='5b73edeac54c39e81d887bdaf482088a9c28ceb31f57070aa8a95f6ca2da21d8';new=hashlib.sha256((S/'deploy/router/brain_spawn_helper.py').read_bytes()).hexdigest()
scope=json.loads((R/'SOURCE_SCOPE_PENDING.json').read_text())
for rel in scope['pin_consumers']:
 s=read(R/'before',rel);assert s.count(old)==1,rel;write(rel,s.replace(old,new))
# MANIFEST is a measured package input: update exactly the three covered FILE hashes.
rel='src/trader_safebox/data/MANIFEST.toml';base='e191dd12a31089c465ce56c54016e378a58c9b56';data=subprocess.run(['git','-C','C:/Users/NSDAA/CRYPTO','show',base+':'+rel],capture_output=True,check=True).stdout;p=R/'before'/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data);s=data.decode();manifest_rows=[]
for name in ['execution.py','helper_client.py','reply.py']:
 path='src/trader_safebox/attestd/'+name;before=hashlib.sha256((R/'before'/path).read_bytes()).hexdigest();after=hashlib.sha256((S/path).read_bytes()).hexdigest();pattern='path = "'+re.escape(path)+'"\\nkind = "FILE"\\nsha256 = "'+before+'"';replacement='path = "'+path+'"\nkind = "FILE"\nsha256 = "'+after+'"';s,n=re.subn(pattern,lambda m:replacement,s);assert n==1,path;manifest_rows.append({'path':path,'before':before,'after':after})
(S/rel).write_text(s,encoding='utf-8',newline='\n');scope['paths']=sorted(set(scope['paths'])|{rel});scope['expected_paths']=len(scope['paths']);scope['package_manifest_rows']=manifest_rows;(R/'SOURCE_SCOPE_PENDING.json').write_text(json.dumps(scope,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'source_wired':'all26 original finite case plus truthful security','paths':len(scope['paths']),'fixture_pin_pre_format':pin,'IMAGE_helper_pin':new,'MANIFEST_rows':len(manifest_rows)},indent=2))
