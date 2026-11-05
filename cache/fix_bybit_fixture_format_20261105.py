from pathlib import Path
import ast,json,subprocess,hashlib
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/bybit-margin-facts';out=root/'.cache/p6-full-closure/p5-bybit-position-margin-20261104/old-fixture-disposition-20261105'
name='tests/unit/adapters/bybit/test_signed_reads.py';p=tree/name;t=p.read_text(encoding='utf-8');before=ast.dump(ast.parse(t));old='    ]\n    def handler(target: str, _params: Mapping[str, str]) -> tuple[int, object]:';assert t.count(old)==1;t=t.replace(old,old.replace(']\n',']\n\n'));assert ast.dump(ast.parse(t))==before;p.write_bytes(t.encode('utf-8'))
files=[name,'tests/unit/adapters/bybit/test_user_stream.py'];python=root/'.venv/Scripts/python.exe';checks=[]
for i,cmd in enumerate([[str(python),'-I','-m','ruff','format','--check',*files],[str(python),'-I','-m','mypy','--no-incremental',*files]]):
 r=subprocess.run(cmd,cwd=tree,capture_output=True,text=True,encoding='utf-8');(out/f'format-remedy-{i}.log').write_bytes((r.stdout+r.stderr).encode('utf-8'));checks.append({'command':cmd,'exit':r.returncode})
 if r.returncode:break
green=len(checks)==2 and all(c['exit']==0 for c in checks);(out/'format-remedy-proof.json').write_bytes(json.dumps({'original_ruff_check_reused_AST_exact':True,'only_blankline_added':True,'checks':checks,'green':green,'hashes':{n:hashlib.sha256((tree/n).read_bytes()).hexdigest() for n in files}},indent=2).encode('utf-8'))
result=' ORIGINALfocusedformat-only failure atSignedReads216 preserved (Ruffcheck alreadyPASS, mypyunrun). CorrectedONLYmissingblankline beforelocalhandler, ALLAST exact; '+('changedformatcheck+previouslyunrunmypy nowGREEN, previousRuffcheck retained underAST/inputproof. Exactfailed2 native next, no source/payload/assertion change or24/194 replay.' if green else 'STATIC_WIP stillFAILED; nativeSTOP seeformat-remedy-proof.json, exacttoolcause next/no readiness.')
p=tree/'docs/HANDOFF.md';lines=p.read_text(encoding='utf-8').splitlines();hits=0
for i,line in enumerate(lines):
 if line.startswith('- **P5 Bybit position margin correctness B2 CURRENT'):lines[i]=line+result;hits+=1
 elif line.startswith('| P5 Bybit position margin correctness B2 |'):
  c=line.split('|');c[3]=c[3].rstrip()+result+' ';lines[i]='|'.join(c);hits+=1
 elif line.startswith('- ROOT current2026-11-05:'):lines[i]=line+result;hits+=1
assert hits==3
p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'));subprocess.run(['git','add',name,'docs/HANDOFF.md'],cwd=tree,check=True);subprocess.run(['git','commit','-m','test(Bybit): format only the corrected actual account fixture' if green else 'WIP: retain exact Bybit fixture static failure'],cwd=tree,check=True);subprocess.run(['git','push','origin','HEAD'],cwd=tree,check=True)
print(json.dumps({'head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=tree,text=True).strip(),'static_green':green}))
if not green:raise SystemExit(1)
