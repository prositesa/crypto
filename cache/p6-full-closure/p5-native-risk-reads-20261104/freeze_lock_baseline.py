import ast,hashlib,json,pathlib,subprocess
B=pathlib.Path('C:/Users/NSDAA/CRYPTO');W=B/'.claude/worktrees/project-status-remaining-dd262f';O=pathlib.Path(__file__).parent
paths=['src/trader/store/repos/risk_publication.py','src/trader/sys/service/native_risk_reads.py','tests/unit/service/test_native_risk_reads.py'];exe=str(B/'.venv/Scripts/python.exe');results={}
for path in paths:
    p=W/path;s=p.read_text(encoding='utf-8');r=subprocess.run([exe,'-I','-B','-m','ruff','format','--no-cache','--stdin-filename',path],cwd=W,input=s.encode('utf-8'),capture_output=True,check=True)
    assert ast.dump(ast.parse(s))==ast.dump(ast.parse(r.stdout.decode('utf-8')));p.write_bytes(r.stdout)
for name,args in [('ruff',['ruff','check','--no-cache',*paths]),('format',['ruff','format','--no-cache','--check',*paths]),('mypy',['mypy','--strict','--no-incremental','--cache-dir',str(O/'mypy-cache'),*paths])]:
    r=subprocess.run([exe,'-I','-B','-m',*args],cwd=W,capture_output=True);raw=r.stdout+r.stderr;(O/(name+'-lock-baseline.log')).write_bytes(raw)
    results[name]=r.returncode;(O/'STATIC-LOCK-BASELINE.json').write_text(json.dumps(results),encoding='utf-8');print(name,r.returncode,raw.decode('utf-8',errors='replace')[:2500],flush=True)
    if r.returncode:raise SystemExit(r.returncode)
def git(root,*args):return subprocess.check_output(['git','-C',str(root),*args]).decode('utf-8').strip()
s=(B/'docs/HANDOFF.md').read_text(encoding='utf-8');lines=s.splitlines()
for i,line in enumerate(lines):
    if line.startswith('- **P5 E17 actual native risk read source CURRENT'):
        lines[i]='- **P5 E17 actual native risk read source LOCK BASELINE (ROOT01a187fc / win-naji):** Firstsourced1a/2037ZIPdeae/native49041queued preservesAR-R-01-SQL+mutablewaitfindings. RootnowtranslatedSQLinsideStore/pinnednativeintwait+preIOdriftguard/newrefusaltests/static3GREEN; SAMEreview additionally foundblockingpublicationLock. Newrealheld-lock causalcase committedBEFORElockremedy, intentionallyknownUNQUALIFIED/notready; NEXTfrozenbaselineONE/nativewitness thennonblockingcapture+currentdigestrepair/actualSIZE/review/gates/servicebinding. No alteredfinancialalgorithms/limits/grants.'
    elif line.startswith('| P5 E17 actual native risk read source |'):
        lines[i]='| P5 E17 actual native risk read source | ROOT01a187fc / win-naji; LOCK BASELINE | SQLboundary+waitpinrepairs/static3GREEN/newheld-publication-lockcase BEFOREremedy; originald1a/native49041queued preserved. KnownblockinglockOPEN; nativecausal/currentgates/SIZE/SAMEreview/servicebindingOPEN. |'
    elif line.startswith('- ROOT current2026-11-04:'):
        lines[i]=line+' NativeRiskReadnewsource/static3GREEN/SQL+waitrepairs; blockingLockcausalbaselineOPEN.'
text='\n'.join(lines)+'\n'
for root in (W,B):
    (root/'docs/HANDOFF.md').write_bytes(text.encode('utf-8'));git(root,'add','docs/HANDOFF.md',*(paths if root==W else []));git(root,'commit','-m','test: preserve real publication lock read timeout causal baseline' if root==W else 'docs: preserve native risk read boundary budget and lock findings')
target=B/'.cache/p5-native-risk-read-lock-baseline1';wrapper=B/'.cache/p6-full-closure/frozen_native.py'
subprocess.run(['C:/Python314/python.exe','-I','-B',str(wrapper),'freeze',str(W),str(target)],check=True)
(O/'LOCK-BASELINE-FROZEN.json').write_text(json.dumps({'head':git(W,'rev-parse','HEAD'),'target':str(target),'known_lock_failure_unfixed':True,'native_unrun':True,'SQL_boundary_and_wait_repaired':True},indent=2),encoding='utf-8')
print('Baseline frozen; no native started while router busy.',flush=True)
