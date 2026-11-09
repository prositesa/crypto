from pathlib import Path
import ast
import datetime
import hashlib
import importlib.util
import json
import subprocess
import sys
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/c85-targets-796b'
Q=R/'.cache/claude-85437152/router-test-containers';head='796b83292e8fdc401f3b106502b0e57e21330803'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip()==head
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W)
spec=importlib.util.spec_from_file_location('_root_closed_target_review',W/'scripts/linux_gate.py')
assert spec and spec.loader;gate=importlib.util.module_from_spec(spec);sys.modules[spec.name]=gate;spec.loader.exec_module(gate)
cases=[];fixture=Q/'ROOT_TARGET_ASSERTION_DATA.json';assert not fixture.exists()
for name,host in (('test','root@172.31.0.3'),('test2','root@172.31.0.4'),('test3','root@172.31.0.5')):
    for document in ({},{'test_host':'root@172.31.0.3','test_port':22}):
        fixture.write_text(json.dumps(document),encoding='utf-8');target=gate.router_target(fixture,name=name)
        assert (target.host,target.port,target.name)==(host,22,name);cases.append({'name':name,'valid_default_assertion':True})
    for document in ({'test_host':'root@172.31.0.2'},{'test_host':'root@0172.31.0.2'},{'test_host':'root@172.31.0.4'},{'test_host':'ROOT@172.31.0.3'},{'test_port':True},{'test_port':'22'},{'test_port':23}):
        fixture.write_text(json.dumps(document),encoding='utf-8')
        try:gate.router_target(fixture,name=name)
        except gate.InfraError:pass
        else:raise AssertionError(document)
        cases.append({'name':name,'unsafe_default_assertion_refused':document})
    job=gate.RouterJob('pytest','A',('tests/unit/config',),'',name)
    doc=gate.job_document('ROOT-TARGET-DATA',job,venv='0'*64)
    assert doc.get('target','test')==name
    for bad in ('root@172.31.0.2','root@0172.31.0.2','root@trader-test',host.upper()):
        try:gate.RouterTarget(host=bad,port=22,name=name)
        except gate.UsageError:pass
        else:raise AssertionError(bad)
fixture.write_text(json.dumps({'grade':'FINAL_VALID_DATA_ONLY_NO_CREDENTIALS','test_host':'root@172.31.0.3','test_port':22}),encoding='utf-8')
for leg in ('A','B'):
    d=json.loads((R/'.cache/integration/receipts'/f'PRE-targets-796b-{leg}.json').read_text(encoding='utf-8'))
    assert d['exit']==0 and d['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and d['before']['head']==d['after']['head']==head
config=W/'tests/unit/config';assert config.is_dir()
for p in config.rglob('*.py'):
    t=ast.parse(p.read_text(encoding='utf-8'))
    for n in ast.walk(t):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize' and n.args:
            v=n.args[0]
            if isinstance(v,ast.Constant) and isinstance(v.value,str):assert 'request' not in [x.strip() for x in v.value.split(',')]
out=Q/'ROOT_796B_SINGLE_PROBE_SOURCE_ACK.json';assert not out.exists()
out.write_text(json.dumps({'grade':'CLOSED_LITERAL_TARGET_SOURCE_REVIEW_AND_SINGLE_PROBE_ACK_ONLY','head':head,
    'actual_host_DATA_cases':cases,'no_network_during_data_review':True,
    'reviewed':'all3fixedliteralhost+int22 BEFORESSH; manifest onlyexactdefault assertion for everyselector; jobdocument roundtrip target; existing router-side hostname/root/testscratch/noproduct check beforecopy and beforelock',
    'x86_affected':'A/B2023+approvedSI5skip each exact796bCLEAN retained/no replay',
    'probe1':'sequentialtest2/test3 config fromOWNdetachedcleanper-runW; whole selectedtargetsummary+runremoved+sourceidentity required',
    'probe2':'NOTYETACKED; requireactualsingleGREEN, baseline+2wayresourcebefore/during/after inclhostRAM>=6GiB,targetcgroupOOMandIOpressure/SQLitewait evidence,maxRSS, <=1.5xbaseline, no failure/cleanup uncertainty; no thirdjob',
    'no_E2E_or_fullphase_acceptance_from_probe':True},indent=2)+'\n',encoding='utf-8')
for name in ('test2','test3'):
    run=R/f'.claude/worktrees/run-targets-796b-{name}-single'
    assert not run.exists()
    subprocess.run(['git','worktree','add','--quiet','--detach',str(run),head],cwd=R,check=True)
    assert not subprocess.check_output(['git','status','--porcelain'],cwd=run)
p=R/'docs/HANDOFF.md';b=p.read_bytes();s=b.decode('utf-8');stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry='ANSWER '+stamp+' TO CLAUDE: FULL15:45source/probeplan READ. Rootindependentactualclosedtargetsource/HostDATAreview ACK in .cache/claude-85437152/router-test-containers/ROOT_796B_SINGLE_PROBE_SOURCE_ACK.json exact796b83292e8fdc401f3b106502b0e57e21330803; all3literalrootIP+int22/defaultmanifestassertions validatedbeforeSSH, unsafealiases/.2/user/ports/typesREFUSED, jobtarget roundtrip. A/B2023affectedCLEAN retainednotreplayed. ACK PROBE1 sequentialtest2then3/tests/unit/config ONLY, RootexecutesfromOWN DETACHEDclean C:/Users/NSDAA/CRYPTO/.claude/worktrees/run-targets-796b-test2-single andrun-targets-796b-test3-single, explicit--target/receipt/no.3job. Existingtoolcheckhostname/root/testscratch/no-product BEFOREcopy required, ownvenv/lock measuredbyfirstactualrun. AllnativejobsRootqueueonly. PROBE2NOTYETACK untilsinglesactualGREEN+sourceboundtargetsummary/runremoved: existing<=1.5baseline/hostMemAvailablemin6GiB10s/maxRSS/SQLitedeadline/cleanup criteria ACKasPLAN; additionally record eachtargetcgroupmemory.events OOMcounters andio.pressure/io.stat BEFORE/DURING/AFTER (orpreciseequivalentrealSQLitewaitmeasurement), no inference noOOM merelyfromGREEN. Publicreadonlyresourcecensusonly, no productiontests/datawrites; sourceobserverplan review before2way. Ifmetricsabsent/uncertain2wayNOTaccepted/no guessedretry. Thirdnativejobunreleased. NativeE2Efurthestunchanged8d7startup/P4 thenfirstorderREFUSED; newtargetsarepathcapacitynotorderprogress. SI9retirement.3remainsyourpriority; Root failedf733measurement actualBREADTH61/60nowE11fullpeerfix, PRIMARYaccountpublisher/realS9recovery producer next; full5/6OPEN.'
s=s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry+'\n',1)
assert p.read_bytes()==b;p.write_bytes(s.encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=R,check=True);subprocess.run(['git','commit','-m','Approve only literal target single probes to unblock the PAPER path'],cwd=R,check=True);subprocess.run(['git','push','origin','main'],cwd=R,check=True)
subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'_wf/codex-01a187fc/watch_inbox.py'),'--ack'],cwd=R,check=True)
