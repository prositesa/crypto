from pathlib import Path
import json,hashlib,subprocess
root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024';tree=root/'.claude/worktrees/codex-p5-e0-guardrails';out=base/'pr10-accepted-main-active-propagation/PR14';out.mkdir(parents=True,exist_ok=False)
def git(t,*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=t,text=True,encoding='utf-8').strip()
def run(t,*a,check=True):return subprocess.run(['git','-c','core.fsmonitor=false',*a],cwd=t,check=check)
oldhead=git(tree,'rev-parse','HEAD');assert oldhead=='e24963d40c487cfebc9a5f6fa500913515461e27' and not git(tree,'status','--porcelain');mainhead=git(root,'rev-parse','HEAD');assert mainhead=='d1294b37e6794da5e22c802cfc7123eee5ab9e11';run(tree,'fetch','origin','main');assert git(tree,'rev-parse','origin/main')==mainhead
acceptedpaths=set(git(root,'diff','--name-only','c5661b82808cfd735e65d2aef3b673e831b73be5',mainhead).splitlines());assert len(acceptedpaths)==14 and 'docs/HANDOFF.md' in acceptedpaths
protected={}
for line in git(tree,'ls-tree','-r',oldhead).splitlines():
 left,name=line.split('\t');mode,kind,oid=left.split();
 if name not in acceptedpaths:protected[name]=oid
(out/'before.json').write_text(json.dumps({'head':oldhead,'accepted_main':mainhead,'acceptedPR10sourcepaths':sorted(acceptedpaths),'protected_other_blobs':protected},indent=2)+'\n',encoding='utf-8');(out/'HANDOFF.before.md').write_bytes((tree/'docs/HANDOFF.md').read_bytes());v=run(tree,'merge','--no-ff','--no-commit','origin/main',check=False);assert v.returncode in (0,1);assert set(git(tree,'diff','--name-only','--diff-filter=U').splitlines())<={'docs/HANDOFF.md'}
main=(root/'docs/HANDOFF.md').read_bytes();s=main.decode('utf-8');h=s.index('## Historical Now checkpoint before');cur,tail=s[:h],s[h:];cur=cur.replace('ثلاث بوابات على النسخ المدمجة مع Linux جارية.','اكتملت بوابة PR10؛ بوابتا E0 القديمة وأساسات السادسة تواصلان العمل على نسختيهما المجمدتين.',1)
entry='''- **THIS PR14 accepted PR10 dependency integrated:** ordinarymerge actualmain d1294b37
  containingverifiedPR10mergea63. EverypreexistingE0blob outsideaccepted13PR10sourcepaths+
  HANDOFF preserved; newguard24718/test332245 andall359riskpredicates unchanged. Current
  corrected-source acceptance must include this accepted dependency; waitoldgate52643 actual
  disposition beforeone finalcorrected-sourcegate. Actualaffected18PASS/1d1aad3d remains
  valid on unchangedrule/test/nativeorigin, no replay. PR13 oldscopearchive/gate untouched;
  integrate dependencies there andintoSF1/PR15 at theircoherentnextsourcecheckpoint.
''';a=cur.index('- **Workflow / NEXT:**');cur=cur[:a]+entry+cur[a:];cur=cur.replace('Sourcecorrectedacceptance pending after acceptedPR10integration','Sourcecorrectedacceptance pending afterthisacceptedPR10integration')
p=tree/'docs/HANDOFF.md';p.write_bytes((cur+tail).encode('utf-8'));run(tree,'add','--','docs/HANDOFF.md');assert not git(tree,'diff','--name-only','--diff-filter=U');run(tree,'diff','--check','--cached');run(tree,'commit','-m','Merge accepted Kraken foundation into corrected Phase5 guard scope');head=git(tree,'rev-parse','HEAD');after={}
for line in git(tree,'ls-tree','-r',head).splitlines():
 left,name=line.split('\t');after[name]=left.split()[2]
assert all(after.get(n)==oid for n,oid in protected.items());changed=set(git(tree,'diff','--name-only',oldhead,head).splitlines());assert changed<=acceptedpaths;assert not git(tree,'status','--porcelain');run(tree,'push','origin','codex/p5-e0-guardrails');receipt={'head':head,'before':oldhead,'accepted_main':mainhead,'ordinary_merge':True,'protected_old_e0_blobs_exact':len(protected),'changed_only_accepted_PR10_paths_plus_handoff':sorted(changed),'native_affected18':'PASS qualified unchanged exactrule24718/test332245; no rerun','required_corrected_source_gate':'notstarted; waitoriginal52643terminalthennecessarynewscopegate'};(out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
p=root/'docs/HANDOFF.md';old=p.read_bytes();(out/'canonical-HANDOFF.before.md').write_bytes(old);s=old.decode('utf-8');h=s.index('## Historical Now checkpoint before');cur,tail=s[:h],s[h:];cur=cur.replace('ثلاث بوابات على النسخ المدمجة مع Linux جارية.','اكتملت بوابة PR10؛ بوابتا E0 القديمة وأساسات السادسة تواصلان العمل على نسختيهما المجمدتين.',1);a=cur.index('- **Workflow / NEXT:**');cur=cur[:a]+entry.replace('THIS PR14','PR14').replace('ordinarymerge actualmain d1294b37','committed '+head+'; ordinarymerge actualmain d1294b37')+cur[a:];lines=cur.splitlines();task='P5 E0 native phase-gate identity repair';ix=[j for j,x in enumerate(lines) if x.startswith('| '+task+' |')];assert len(ix)==1;vv=lines[ix[0]].split('|');vv[3]=' CORRECTEDSOURCE '+head+' afterordinaryacceptedmainPR10dependency; oldE0protectedblobs exact, rule24718/test332245/native18PASS1d1aad3d unchanged. Sourcefinal19407040 CLOSED; oldgate52643on1f90finishesnaturally thenrequirednewscopegate. ';lines[ix[0]]='|'.join(vv);cur='\n'.join(lines)+'\n';assert p.read_bytes()==old;p.write_bytes((cur+tail).encode('utf-8'))
for a in [('diff','--check','--','docs/HANDOFF.md'),('add','--','docs/HANDOFF.md'),('commit','-m','docs: record accepted PR10 dependency in corrected E0 source'),('push','origin','main')]:run(root,*a)
print(json.dumps(receipt),flush=True)