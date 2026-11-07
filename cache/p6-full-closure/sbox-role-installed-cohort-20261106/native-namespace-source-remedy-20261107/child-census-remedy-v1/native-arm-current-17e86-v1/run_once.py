"""One fixed official native child-census leg. No Root execution or retry API."""
from pathlib import Path
import ast
import fnmatch
import hashlib
import json
import os
import stat
import subprocess
import sys

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WORK=ROOT/'.claude/worktrees/p6-arm-installed-role'
HERE=Path(__file__).resolve().parent
FROZEN=HERE.parent/'frozen-current-17e86'
HEAD='17e86d23221752ab2bddcdad597b763c54ec4948'
ZIP='e7db8a9d825be11211da1d291cef65f84f1fda42e3397064df3b2fb13b813e74'
GATE='4c7931aea59a92c75abce25cd63936500bb6d9e382c1b09064429d70bcb6e765'
REVIEW='5847998c9b1c48405207c53150f5df58283659a2a5bc2d65a8396e50cdeda40a'
LABEL='P6-ROLE-CENSUS-17E86-ARM'
SELECTORS=['tests/unit/scaffold/test_linux_si9_root_control.py::test_installed_role_subreaper_retires_actual_escaped_descendant_session', 'tests/unit/scaffold/test_linux_si9_root_control.py::test_installed_role_subreaper_refuses_an_existing_unowned_child', 'tests/unit/scaffold/test_linux_si9_root_control.py::test_role_native_proc_record_matches_actual_self_parent_and_birth', 'tests/unit/scaffold/test_linux_si9_root_control.py::test_role_proc_record_refuses_malformed_data', 'tests/unit/scaffold/test_linux_si9_root_control.py::test_role_disappeared_census_entry_cannot_ignore_actual_live_foreign_process']
PRUNED={'.git','.venv','.cache','_wf','.pytest_cache','.hypothesis','.import_linter_cache','__pycache__','.mypy_cache','.ruff_cache'}

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*args): return subprocess.check_output(['git',*args],cwd=WORK)
def require(value,reason):
    if not value: raise RuntimeError(reason)

def source_state():
    require(git('rev-parse','HEAD').decode().strip()==HEAD,'wrong HEAD')
    require(not git('status','--porcelain'),'source not clean')
    require(Path(git('rev-parse','--path-format=absolute','--git-common-dir').decode().strip()).resolve()==(ROOT/'.git').resolve(),'foreign source')
    m=json.loads((FROZEN/'manifest.json').read_text(encoding='utf-8'))
    require(m['head']==HEAD and m['file_count']==2410 and m['all_git_blobs_match'] is True,'wrong full Git basis')
    require(sha(FROZEN/'frozen.zip')==m['archive_sha256']==ZIP,'ZIP changed')
    require(sha(WORK/'scripts/linux_gate.py')==GATE,'original Gate changed')
    require(sha(HERE.parent/'ROOT_CENSUS_SOURCE_REVIEW.json')==REVIEW,'source review changed')
    actual=set()
    for parent,dirs,files in os.walk(WORK,followlinks=False):
        keep=[]
        for name in dirs:
            if name in PRUNED: continue
            path=Path(parent)/name
            require(not path.is_symlink() and not path.is_junction(),'redirected directory')
            keep.append(name)
        dirs[:]=keep
        for name in files:
            path=Path(parent)/name; rel=path.relative_to(WORK).as_posix()
            if rel=='.git': continue
            info=path.lstat()
            require(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and not path.is_symlink(),'nonregular/linked source')
            actual.add(rel)
    require(actual==set(m['files']),'physical source set changed')
    for name,pin in m['files'].items():
        for base in (WORK,FROZEN/'source'):
            p=base/name; info=p.lstat()
            require(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and not p.is_symlink() and sha(p)==pin,'source changed: '+name)
    return {'head':HEAD,'index_sha256':hashlib.sha256(git('ls-files','--stage','-z')).hexdigest(),'manifest_sha256':sha(FROZEN/'manifest.json'),'archive_sha256':ZIP,'files':2410}

def projection_and_selector():
    text=(WORK/'scripts/linux_gate.py').read_text(encoding='utf-8'); tree=ast.parse(text)
    selected=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in {'snapshot_files','snapshot_refusal','write_pack','_router_run','check_unpacked','router_main'}]
    require(len(selected)==6,'original source chain missing')
    assignment={n.target.id:n.value for n in tree.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name)}
    names=ast.literal_eval(assignment['SECRET_NAMES'])
    require(isinstance(names,tuple) and 'bootstrap.toml' in names,'original refusal policy changed')
    m=json.loads((FROZEN/'manifest.json').read_text(encoding='utf-8'))
    # Exact original name-policy projection. Every source node is a verified
    # regular tracked file; no ignored/untracked/pruned additions are accepted.
    require(set(git('ls-files','-z','--cached','--others','--exclude-standard').decode('utf-8').split('\0'))-{''}==set(m['files']),'snapshot list changed')
    require(not git('ls-files','-z','--cached','--ignored','--exclude-standard'),'tracked ignored input')
    rejected={}
    for name in m['files']:
        parts=name.split('/')
        require(not name.startswith('/') and '\\' not in name and not any(x in {'','.','..'} for x in parts),'unsafe source path')
        require(not any(x in PRUNED or x.lower() in {'secret','secrets'} for x in parts[:-1]),'unexpected source directory exclusion')
        if any(fnmatch.fnmatchcase(parts[-1].lower(),pattern) for pattern in names): rejected[name]='secret name'
    require(rejected=={'deploy/router/bootstrap.toml':'secret name'},'unexpected snapshot refusal')
    t=ast.parse((FROZEN/'source'/'tests/unit/scaffold/test_linux_si9_root_control.py').read_text(encoding='utf-8'))
    functions=[n for n in t.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in {s.split('::')[1] for s in SELECTORS}]
    require(len(functions)==5,'wrong literal test scope')
    # A file selector is literal and validated without importing any test.
    count=0
    for n in functions:
        cases=1
        for deco in n.decorator_list:
            if isinstance(deco,ast.Call) and isinstance(deco.func,ast.Attribute) and deco.func.attr=='parametrize':
                argnames=ast.literal_eval(deco.args[0]); require('request' not in ([x.strip() for x in argnames.split(',')] if isinstance(argnames,str) else argnames),'reserved pytest name')
                require(isinstance(deco.args[1],(ast.List,ast.Tuple)),'nonliteral case list')
                cases*=len(deco.args[1].elts)
        count+=cases
    require(count==9,'wrong literal affected9 count')
    return {'full_git_files':2410,'projected_files':2409,'refused':rejected,'gate_sha256':GATE,'source_chain_ast_sha256':hashlib.sha256(''.join(ast.dump(n,include_attributes=False) for n in selected).encode()).hexdigest(),'selection':SELECTORS,'literal_cases':count,'transmitted_tar_digest_retained':False,'proof_limit':'Original reviewed pack/source/target/fetch/cleanup chain plus held full physical Git identities; no invented retained tar digest or per-entry target hash receipt'}

def findings(s):
    failures=[]
    def expect(value,message):
        if not value: failures.append(message)
    expect(s.get('verdict')=='GREEN' and s.get('findings')==[] and s.get('complete') is True,'official judge not complete GREEN')
    expect(s.get('machine')=='aarch64' and s.get('python')=='3.14.8','wrong native runtime')
    expect(s.get('router',{}).get('removed') is True,'own run retirement not proven')
    expect(s.get('job',{}).get('mode')=='pytest' and s['job'].get('leg')=='B' and s['job'].get('args')==SELECTORS,'wrong native selection')
    expect(s.get('pack',{}).get('files')==2409 and s['pack'].get('skipped')==0 and s['pack'].get('refused')=={'secret name':1},'wrong original snapshot projection')
    report=s.get('steps',{}).get('pytest-B',{}).get('report',{})
    expect(report.get('outcomes')=={'passed':9} and report.get('exit_status')==0 and report.get('deselected')==0 and report.get('failures')==[] and report.get('skips')=={},'not strict9PASS')
    return failures

def main():
    require(len(sys.argv)==1,'fixed caller takes no arguments')
    before=source_state(); projection=projection_and_selector(); caller=sha(Path(__file__))
    require(not (WORK/'.cache/linux-gate'/LABEL).exists(),'never reuse an official attempt')
    fd=os.open(HERE/'ATTEMPT_STARTED.json',os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    command=[sys.executable,'-I','-B',str(WORK/'scripts/linux_gate.py'),'router-pytest','--leg','B','--label',LABEL,'--',*SELECTORS]
    with os.fdopen(fd,'w',encoding='utf-8') as out: json.dump({'head':HEAD,'command':command,'source':before,'projection':projection,'caller_sha256':caller,'phase_accepted':False},out,indent=2)
    log=HERE/'native.log'; require(not log.exists(),'do not overwrite evidence')
    with log.open('w',encoding='utf-8',newline='\n') as out:
        code=subprocess.run(command,cwd=WORK,stdout=out,stderr=subprocess.STDOUT,check=False).returncode
    errors=[]; after=None; projection_after=None
    try: after=source_state()
    except (OSError,RuntimeError,ValueError,subprocess.SubprocessError) as e: errors.append('source postguard: '+type(e).__name__)
    try: projection_after=projection_and_selector()
    except (OSError,RuntimeError,ValueError,subprocess.SubprocessError) as e: errors.append('projection postguard: '+type(e).__name__)
    reports=list((WORK/'.cache/linux-gate'/LABEL).glob('run-*/summary.json'))
    summary=json.loads(reports[0].read_text(encoding='utf-8')) if len(reports)==1 else {}
    errors+=findings(summary)
    if code!=0: errors.append('official command nonzero')
    if before!=after or projection!=projection_after or sha(Path(__file__))!=caller: errors.append('source/index/projection/caller changed')
    result={'status':'QUALIFIED_NATIVE_CHILD_CENSUS_COMPONENT_ONLY' if not errors else 'RED_OR_UNQUALIFIED','exit':code,'findings':errors,'source_before':before,'source_after':after,'projection_before':projection,'projection_after':projection_after,'caller_sha256':caller,'summary_path':str(reports[0]) if len(reports)==1 else None,'summary':summary,'raw_log_sha256':sha(log),'native_installed_role_accepted':False,'phase_accepted':False}
    (HERE/'RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:result[k] for k in ('status','exit','findings','raw_log_sha256')}),flush=True)
    return 1 if errors else 0

if __name__=='__main__': raise SystemExit(main())
