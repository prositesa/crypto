"""One bounded public metadata read of the actual installed-role incident."""
import ast
import hashlib
import importlib.util
import json
import shlex
import sys
from pathlib import Path

C = Path('C:/Users/NSDAA/CRYPTO')
A = Path(__file__).parent
S = C/'.cache/integration/frozen/DIAG-P6-SBOX-ROLE-D134-TEST-20261126'
O = A/'installed-role-2b9-readonly'
HEAD = 'd13450912708bf717db7c271deeaf466a20f0134'
RUN = 'DIAG-P6-SBOX-ROLE-D134-TEST-20261126--role-2b9cad1166fe96461bf8eac1cc86a6da'
LABEL = 'META-P6-SBOX-ROLE-2B9-TEST-20261126'
PROBE = C/'.cache/integration/p6-core-portal-12ff-custody-01a20b61/v3-current-case-disposition/native_readonly_probe.py'
RAW = C/'.cache/linux-gate/DIAG-P6-SBOX-ROLE-D134-TEST-20261126/run-0001'


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(name, value):
    with (O/name).open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, indent=2, sort_keys=True)
        stream.write('\n')


def selected(source, names):
    tree = ast.parse(source)
    nodes = [node for node in tree.body if getattr(node, 'name', None) in names]
    assert {node.name for node in nodes} == set(names)
    text = '\n\n'.join(ast.unparse(node) for node in nodes)
    assert ast.dump(ast.parse(text), include_attributes=False) == ast.dump(ast.Module(body=nodes, type_ignores=[]), include_attributes=False)
    return text


def build(gate):
    pre = json.loads((RAW/'precondition-census.json').read_bytes())
    creation = json.loads((RAW/'creation.json').read_bytes())
    assert creation == {'dev':19, 'format':'linux-gate.role-staging.v1', 'ino':23074765, 'run':RUN}
    assert pre['binding']['head'] == HEAD and pre['binding']['run'] == RUN
    assert pre['census']['raw']['paths']['/data'] == ['d',1000,1000,488,'ABSENT']
    core = PROBE.read_text(encoding='utf-8')
    names = ['ObservationRefusedError','require','identity','canonical','close_all','pairs','read_record','optional_record','stat_leaf','runner_lock','proc_numbers','pidfd_number','process_from_held','proc_record','active','observer_ancestry','begin_capture_timer']
    scope = selected((S/'scripts/linux_gate.py').read_text(encoding='utf-8'), ['validate_root_role_run','_RootRoleScope'])
    code = '''import hashlib,json,os,re,select,stat,sys,time
from typing import Any
class InfraError(ValueError): pass
class UsageError(ValueError): pass
DIRECTORY=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
LIMIT=4096
STATUS_LIMIT=65536
PROC_MIN_FIELDS=20
RUN_LIMIT=128
ROOT_ROLE_MODE=0o700
_ROOT_ROLE_RUN_RE=re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}--role-[0-9a-f]{32}$')
'''
    code += f'RUN={RUN!r}\nHEAD={HEAD!r}\nDEV,INO=19,23074765\n'
    code += 'EXPECTED_NAMESPACE='+repr(pre['census']['raw']['container']['namespaces'])+'\n'
    code += 'EXPECTED_BOOT='+repr(pre['census']['raw']['container']['boot_id'])+'\n'
    code += "PREFIXES=('/usr/local/lib/trader-vps','/opt/wheels','/opt/bootstrap','/opt/sbox-bootstrap','/run/sbox-local','/run/trader-image-control')\n"
    code += gate._ROOT_NATIVE_NAMESPACE_SOURCE+'\n'+selected(core,names)+'\n'+scope+'\n'
    code += '''
def public_projection(name, body):
    if name=='bootstrap-owner.json':
        require(body['namespaces']==EXPECTED_NAMESPACE,'BOOTSTRAP_NAMESPACE_CHANGED')
        require(body['boot_id']==EXPECTED_BOOT,'BOOTSTRAP_BOOT_CHANGED')
        require(body['pid']==body['pgid']==body['session'],'BOOTSTRAP_SESSION')
    elif name.startswith('prefix-'):
        n=int(name.removeprefix('prefix-').removesuffix('.json'))
        require(body['format']=='linux-gate.role-created-prefix.v1' and body['path']==PREFIXES[n],'PREFIX_BINDING')
        require(type(body['identity']) is list and len(body['identity'])==2 and all(type(v) is int and v>=0 for v in body['identity']),'PREFIX_IDENTITY')
    elif name=='prefixes.json':
        require(body['format']=='linux-gate.role-prefix-ownership.v1' and type(body['prefixes']) is dict and set(body['prefixes'])==set(PREFIXES),'PREFIX_SET')
        for value in body['prefixes'].values():
            require(type(value) is dict and set(value)=={'dev','ino'} and all(type(v) is int and v>=0 for v in value.values()),'PREFIX_MAP')
    elif name=='.runner.lock':
        require(type(body['run']) is str and body['run'].isascii() and len(body['run'])<=RUN_LIMIT and all(type(body[k]) is int and body[k]>=0 for k in ('pid','pgid','leader_start')),'LOCK_TYPES')
    return body

def observe():
    require(sys.platform=='linux' and os.uname().machine=='aarch64' and os.uname().nodename=='trader-test' and sys.version_info[:3]==(3,14,8),'NATIVE_PROFILE')
    require(os.getresuid()==os.getresgid()==(0,0,0),'ACTUAL_ROOT')
    timer=begin_capture_timer()
    scope=None
    try:
        scope=_RootRoleScope(RUN)
        require(scope.directory is not None,'CASE_NAMESPACE_ABSENT')
        directory=scope.directory
        require((os.fstat(directory).st_dev,os.fstat(directory).st_ino)==(DEV,INO),'CREATION_IDENTITY')
        active(timer)
        require(_native_namespace_view()==EXPECTED_NAMESPACE,'CURRENT_NAMESPACE_CHANGED')
        fd=os.open('/proc/sys/kernel/random/boot_id',os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
        try: boot=os.read(fd,129).decode('ascii').strip()
        finally: close_all((fd,),sys.exception())
        require(boot==EXPECTED_BOOT,'CURRENT_BOOT_CHANGED')
        ancestry_before=observer_ancestry(timer)
        records={}
        records['bootstrap-owner.json']=optional_record(directory,'bootstrap-owner.json',frozenset({'format','run','dev','ino','pid','pgid','session','start_ticks','boot_id','namespaces'}))
        records['owner.json']=optional_record(directory,'owner.json',frozenset({'run','pid','pgid','leader_start'}))
        records['uncertainty.json']=optional_record(directory,'uncertainty.json',frozenset({'format','run'}))
        records['prefixes.json']=optional_record(directory,'prefixes.json',frozenset({'format','prefixes'}))
        for n in range(6):
            active(timer);scope.verify()
            name=f'prefix-{n}.json'
            records[name]=optional_record(directory,name,frozenset({'format','path','identity'}))
        active(timer)
        prefixes={path:stat_leaf(path) for path in (*PREFIXES,'/run/trader-sbox-channel')}
        data=stat_leaf('/data')
        lock=runner_lock()
        bootstrap=records['bootstrap-owner.json'].get('public',{})
        owner=records['owner.json'].get('public',{})
        pids={v for v in (bootstrap.get('pid'),owner.get('pid')) if type(v) is int and v>1}
        process_before={str(pid):proc_record(pid) for pid in sorted(pids)}
        all_processes=[]
        unobserved=[]
        names=sorted(int(n) for n in os.listdir('/proc') if n.isdecimal() and int(n)>1)
        require(len(names)<=4096,'PROCESS_LIMIT')
        for pid in names:
            active(timer)
            item=proc_record(pid)
            if item['state']=='UNOBSERVED_CHANGED': unobserved.append(item)
            uid=item.get('credentials',{}).get('Uid',[])
            if set(uid)&{1000,1010} or item.get('pgid') in {bootstrap.get('pgid'),owner.get('pgid')} or item.get('session')==bootstrap.get('session'):
                all_processes.append(item)
        process_after={str(pid):proc_record(pid) for pid in sorted(pids)}
        ancestry_after=observer_ancestry(timer)
        active(timer);scope.verify()
        require((os.fstat(directory).st_dev,os.fstat(directory).st_ino)==(DEV,INO),'FINAL_CREATION_IDENTITY')
        return {'format':'p6.installed-role-public-observation.v1','run':RUN,'source_head':HEAD,'staging_dev':DEV,'staging_ino':INO,'boot_id':boot,'namespaces':EXPECTED_NAMESPACE,'records':records,'prefix_metadata':prefixes,'data_metadata':data,'data_before_provenance':'original precondition-census: directory1000:1000:0750/ACLabsent; historical dev/ino UNRECORDED','lock_record_metadata':lock,'case_owner_before':process_before,'case_owner_after':process_after,'case_or_actor_processes':all_processes,'unobserved_processes':unobserved,'observer_ancestry_before':ancestry_before,'observer_ancestry_after':ancestry_after,'effects':False,'lock_acquired':False}
    finally:
        try:
            if scope is not None: scope.close()
        finally: close_all((timer,),sys.exception())

result=observe()
print('P6_INSTALLED_ROLE_PUBLIC '+json.dumps(result,sort_keys=True,separators=(',',':')))
'''
    # Serialization only: executable AST and documentation remain present.
    compact = ast.unparse(ast.parse(code))+'\n'
    assert ast.dump(ast.parse(compact),include_attributes=False)==ast.dump(ast.parse(code),include_attributes=False)
    return compact


def main():
    assert not O.exists(), 'One read output already exists; no automatic retry'
    O.mkdir()
    q=load('p6_role_2b9_workflow',C/'_wf/claude-85437152/qualify.py')
    gate=load('p6_role_2b9_gate',S/'scripts/linux_gate.py')
    before=q.receipt.ident(S)
    assert before['head']==HEAD and not before['status_porcelain']
    assert sha(S/'scripts/linux_gate.py')=='5861c7f2d0528943258f99a015deb18ed8f0c94f1a08a4d5d1fc2f47737f8d96'
    assert sha(RAW/'precondition-census.json')=='22db377734fedc7e33936d0b9e521960813d2d36859b454aa19d6c5d18d7eb0a'
    program=build(gate)
    command='/usr/local/bin/python3.14 -I -B -c '+shlex.quote(program)
    assert len(command)<32000, len(command)
    (O/'native-reader.py').write_text(program,encoding='utf-8',newline='\n')
    link=gate.RouterLink.default('test')
    assert link.target.name=='test' and link.target.host=='root@172.31.0.3'
    record={'scope':'ONE_READONLY_INSTALLED_ROLE_2B9_PUBLIC_METADATA','before':before,'source':str(S),'run':RUN,'program_sha256':hashlib.sha256(program.encode()).hexdigest(),'command_characters':len(command),'effects':False,'lock_acquire':False,'inputs':{str(p):sha(p) for p in (PROBE,S/'scripts/linux_gate.py',RAW/'precondition-census.json',RAW/'creation.json')}}
    primary=None
    clock=gate.source_clock(S)
    try:
        gate.check_target(link,O)
        record['read_started_utc']=clock.now_utc().isoformat()
        try: code,output=link.remote(command,cwd=O,timeout_s=15,log=O/'public-read.log')
        finally: record['read_ended_utc']=clock.now_utc().isoformat()
        record['exit']=code
        rows=[line.removeprefix('P6_INSTALLED_ROLE_PUBLIC ') for line in output.splitlines() if line.startswith('P6_INSTALLED_ROLE_PUBLIC ')]
        if code!=0 or len(rows)!=1: raise RuntimeError('Actual public read refused; no retry')
        facts=json.loads(rows[0]);save('public-facts.json',facts)
        record['status']='OBSERVED_PUBLIC_METADATA_ONLY'
    except BaseException as error:
        primary=error
        record['status']='READ_REFUSED'
        record['error_type']=type(error).__name__
        record['error']=str(error)
    finally:
        after=q.receipt.ident(S);record['after']=after
        record['source_held']=all(before[k]==after[k] for k in ('head','tree','tracked_index_sha256')) and not after['status_porcelain']
        if not record['source_held']: primary=primary or RuntimeError('Source changed across read')
        save('RESULT.json',record)
    archive,digest=q.archive_logs(O,S,LABEL)
    save('ARCHIVE.json',{'path':str(archive),'sha256':digest,'no_effects':True})
    print(json.dumps({'status':record['status'],'exit':record.get('exit'),'source_held':record['source_held'],'archive_sha256':digest,'facts':str(O/'public-facts.json')}))
    if primary is not None: raise primary


if __name__=='__main__': main()
