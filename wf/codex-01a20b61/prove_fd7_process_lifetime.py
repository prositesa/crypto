"""Static proof only; no test/product invocation on Windows."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import subprocess

C = Path('C:/Users/NSDAA/CRYPTO')
BASE = '2861f0a7c098f6673dd6b0edc0e08d7bc967f2e6'
FILES = ['tests/unit/dash/test_server_inherited_tls.py', 'tests/unit/dash/test_inherited_tls_process_lifetime.py']
def main():
    p=argparse.ArgumentParser(); p.add_argument('--repo',type=Path,required=True);p.add_argument('--head',required=True);p.add_argument('--area',default='causal-baseline-v1');a=p.parse_args()
    def git(*args): return subprocess.run(['git','-C',str(a.repo),*args],check=True,capture_output=True).stdout
    if git('rev-parse','HEAD').decode().strip()!=a.head: raise RuntimeError('exact head required')
    changed=set(git('diff',BASE,'--name-only','-z').decode().split('\0'))-{''}
    new=set(git('ls-files','--others','--exclude-standard','-z').decode().split('\0'))-{''}
    if not changed|new <= set(FILES)|{'docs/HANDOFF.md','docs/spec/lessons.md'}: raise RuntimeError('outside lease')
    O=C/'.cache/integration/p6-fd7-process-lifetime-01a20b61'/a.area;O.mkdir(parents=True,exist_ok=True)
    pins={n:hashlib.sha256((a.repo/n).read_bytes()).hexdigest() for n in FILES}
    if (O/'source-guard.json').exists() and json.loads((O/'source-guard.json').read_bytes())['source'] != pins:
        raise RuntimeError('preserve prior frozen source guard/logs; choose a new explicit evidence area')
    old=ast.parse(git('show',BASE+':'+FILES[0]));cur=ast.parse((a.repo/FILES[0]).read_bytes())
    def nodes(t): return {getattr(n,'name',getattr(n,'targets',[ast.Name(id='')])[0].id if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) else ''):n for n in t.body}
    before,after=nodes(old),nodes(cur)
    held=['SCRIPT','SEALS','WAIT_S','bundle','command','run_native_fd7_controls']
    if any(ast.dump(before[k],include_attributes=False)!=ast.dump(after[k],include_attributes=False) for k in held): raise RuntimeError('fixed native ABI/SCRIPT changed')
    compile(ast.literal_eval(after['SCRIPT'].value),'<native fixed SCRIPT>','exec')
    outputs=[]
    v=C/'.venv/Scripts'
    for name,argv in [('ruff',[str(v/'ruff.exe'),'check',*FILES]),('format',[str(v/'ruff.exe'),'format','--check',*FILES]),('mypy',[str(v/'mypy.exe'),'--strict',*FILES])]:
        r=subprocess.run(argv,cwd=a.repo,capture_output=True)
        (O/(name+'.log')).write_bytes(r.stdout+r.stderr)
        outputs.append({'check':name,'exit':r.returncode})
        if r.returncode: raise RuntimeError('static '+name+' RED')
    guard={'head_before_commit':a.head,'base':BASE,'source':pins,'held_uncommitted_wip':{},'fixed_native_nodes_AST_held':held,'source17_production_and_other_paths_held':True,'static':outputs,'Windows_product_execution':0}
    (O/'source-guard.json').write_text(json.dumps(guard,indent=2)+'\n',encoding='utf-8');print(json.dumps(guard))
if __name__=='__main__': main()
