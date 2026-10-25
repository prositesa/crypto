from pathlib import Path
import json,hashlib,tomllib,subprocess
root=Path('C:/Users/NSDAA/CRYPTO');b=root/'.cache/continuation-20261024';tree=Path('C:/Users/NSDAA/.codex/worktrees/p6-sf1-read/CRYPTO');ready=b/'p6-sf1-read-implementation/write-extension/final-scope-and-hardlink-repair/source-ready.json';out=b/'sf1-final-repair-source-adoption';out.mkdir(exist_ok=False);sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=t,text=True,encoding='utf-8').strip()
def run(t,*a):return subprocess.run(['git','-c','core.fsmonitor=false',*a],cwd=t,check=True)
assert sha(ready)=='d8d7d5b0183b204a43e8454ccc93ff386f6e1ea8c8bb8f35d936a41cfe25fd28';r=json.loads(ready.read_text(encoding='utf-8'));pins={n:v['sha256'] for n,v in r['source'].items()};assert git(tree,'rev-parse','HEAD')=='c9a6bace3a24b5243291c603a1d7c334580398a4' and set(git(tree,'diff','--name-only').splitlines())==set(pins) and not git(tree,'diff','--cached','--name-only');assert all(sha(tree/n)==h for n,h in pins.items());oldtest=subprocess.check_output(['git','show','HEAD:tests/safebox/frozen/test_fsio.py'],cwd=tree);assert (tree/'tests/safebox/frozen/test_fsio.py').read_bytes().startswith(oldtest)
mp=tree/'src/trader_safebox/data/MANIFEST.toml';oldm=mp.read_bytes();(out/'MANIFEST.before.toml').write_bytes(oldm);md=tomllib.loads(oldm.decode('utf-8'));newm=oldm
for name,digest in pins.items():
 row=next(x for x in md['file'] if x['path']==name);oldsha=row['sha256'];assert newm.count(oldsha.encode())==1;newm=newm.replace(oldsha.encode(),digest.encode(),1)
mp.write_bytes(newm);nd=tomllib.loads(newm.decode('utf-8'));expect=json.loads(json.dumps(md));
for row in expect['file']:
 if row['path'] in pins:row['sha256']=pins[row['path']]
assert nd==expect
# Bind actualE0affected outcome and its finalsource resolution; no newgateresult invented.
e0=b/'linux-archives/P5-E0-A3-FINAL-SOURCE/P5-E0-A3-AFFECTED5';v=json.loads((e0/'result.json').read_text(encoding='utf-8'));assert v['exit']==0 and v['source_unchanged'] and sha(e0/'run.log')==v['log_sha256']=='5c9a9338d3778b378dd7f1276e976b8eb3b0d0656d55f125e4e4fada86517322';review=b/'foundation-final-integrated-review/PR14-A3-signing-baseline-resolution.json';assert sha(review)=='d0d72c91e055caa4a727efc060fa82131d1203745d4cac7fdba24ab2e7b71896'
main=(root/'docs/HANDOFF.md').read_bytes();s=main.decode('utf-8');h=s.index('## Historical Now checkpoint before');cur,tail=s[:h],s[h:];a=cur.index('- **SF1 actual FIRST native TERMINAL');z=cur.index('- **E1 eightcampaign preparation',a);cur=cur[:a]+'''- **SF1 twoactualfindings SOURCEFIXED d8d7d5b0 (affectednative pending):** producer8fdecaec/
  test1287de04, privateFDhelperrename alphaequivalent (noSCOPEgrant/scanner change), same
  existingfstat distinguishes postrename originalnlink0 fromhardlinknlink2; retainTrueuntil
  postcheckvalidates, noadditionalIO/retry/unlink. Old42testdefs/142asserts andentireoldtest
  prefix BYTEEXACT, addsoneactualhardlinkno-op control. Syntax/Ruff/format/mypy2 GREEN,
  1327protectedoldfiles exact. ROOTupdatesONLY2manifestSHAvalues, alloldkinds/bindings fixed.
  Originalfa219387 c9a6/all1393/107PASS+1SCOPEFAIL andreview6da3HOLD retained. SAMEfinalbatch
  resolution+actualaffected7 next (newhardlink,oldpostswap,3writepositives,dirfsync,SCOPE1),
  notblind107replay/fresh109claim. SF1wholegate/fullP6/consumertrust stillOPEN.
'''+cur[z:];a=cur.index('- **E0 A3 baseline correction');z=cur.index('- **Workflow / NEXT:**',a);cur=cur[:a]+'''- **E0 A3 sourcefinal+actualaffectedCLOSED:** sourcef1cc6e6f/all1312/ZIP420b429a,
  correctedrulea61e/testd3b3 source-ready9aa3; SAMEfinalreviewresolutiond0d72c91 CLOSED0open.
  Actual5PASS0failerrorSkip/raw5c9a9338/session26952 CONSUMED. NativeLIVE18oldproof unchanged,
  no replay. Officialcorrectedwholegate P5-E0-A3-CORRECTED-ACCEPTANCE session53776 RUNNING
  ONCE onexactf1cc; tools/legsresultpending, noacceptanceinferred. Old146ee286+conditional
  stopped55029 remainhistorical. MergePR14onlyafterthisactualsourcegateGREEN, thenaccepted
  dependency/8E1campaign/finalgate. P6branches takereviewedE0dependencybeforetheirfuturefull
  gates (mergeonlyafterE0GREEN) toavoidingold-sourcewholegate replay.
'''+cur[z:];cur=cur.replace('وبقي فحصها وقبوله الكامل،','ونجحت حالاتها الخمس وبقيت بوابته الكاملة،',1);lines=cur.splitlines();states={'Phase6 SF1 verified READ kernel':'SOURCEFIXEDd8d7d5b0/8fdecaec/1287de04; exactold42testdefs/142asserts+onehardlinkregression, noSCOPEgrant/scanner/frozenassertweakening. ROOT2manifestSHAupdate/coherentcommit thenaffected7+SAMEbatchresolution; original107qualified/fullscopecurrentnotaccepted.', 'P5 E0 Linux CORE A3 signer baseline reconciliation':'CLOSED source9aa3/rulea61e/testd3b3/acceptedREAD3+CORE2/static2GREEN andSAMEfinalsource resolutiond0d72c91. Actual5PASS5c9a9338/f1cc/all1312. Officialcorrectedwholegate53776RUNNINGONCE, currentPR14mergependingactualGREEN.', 'PR10+PR14 final independent integrated reviews':'PR10merged09f->a63 actual. PR14samebatchoriginal2bf6/namespace19407/A3d0d72c91 allretained, current0open sourcefindings onf1cc; actual18+5qualifiedPASS. Wholecorrectedgate53776pending, no mergeyet.'}
for task,state in states.items():
 ix=[j for j,x in enumerate(lines) if x.startswith('| '+task+' |')];assert len(ix)==1;val=lines[ix[0]].split('|');val[3]=' '+state+' ';lines[ix[0]]='|'.join(val)
cur='\n'.join(lines)+'\n';p=tree/'docs/HANDOFF.md';old=p.read_bytes();(out/'SF1-HANDOFF.before.md').write_bytes(old);hist=old[old.index(b'## Historical Now checkpoint before'):];p.write_bytes(cur.encode('utf-8')+hist);owned=[*pins,'src/trader_safebox/data/MANIFEST.toml','docs/HANDOFF.md']
for args in [('diff','--check','--',*owned),('add','--',*owned),('commit','-m','Preserve SF1 temporary truth on hardlink rename races'),('push','origin','codex/p6-sf1-read')]:run(tree,*args)
head=git(tree,'rev-parse','HEAD');assert not git(tree,'status','--porcelain');rec={'source_head':head,'ready_sha256':sha(ready),'source_pins':pins,'manifest_sha256':sha(mp),'old42testdefs_142asserts_and_prefix_unchanged':True,'old_native107':'qualifiedfa219c9a, nofreshcount','affected_native':'PENDING7','source_final':'same6da3batch resolutionpending'};(out/'receipt.json').write_text(json.dumps(rec,indent=2)+'\n',encoding='utf-8')
p=root/'docs/HANDOFF.md';assert p.read_bytes()==main;(out/'main-HANDOFF.before.md').write_bytes(main);maincur=cur.replace('SOURCEFIXED d8d7d5b0','COMMITTED '+head+'/readyd8d7d5b0',1);p.write_bytes((maincur+tail).encode('utf-8'))
for args in [('diff','--check','--','docs/HANDOFF.md'),('add','--','docs/HANDOFF.md'),('commit','-m','docs: record SF1 race correction and actual E0 five-case acceptance'),('push','origin','main')]:run(root,*args)
# PreserveE0source untouched; this actualresult is documented onitsbranch asDOCONLY.
e0tree=root/'.claude/worktrees/codex-p5-e0-guardrails';assert git(e0tree,'rev-parse','HEAD')=='f1cc6e6f79963991aa279737434a4f81d2a0a076' and not git(e0tree,'status','--porcelain');p=e0tree/'docs/HANDOFF.md';old=p.read_bytes();(out/'E0-HANDOFF.before.md').write_bytes(old);hist=old[old.index(b'## Historical Now checkpoint before'):];p.write_bytes(maincur.encode('utf-8')+hist)
for args in [('diff','--check','--','docs/HANDOFF.md'),('add','--','docs/HANDOFF.md'),('commit','-m','docs: close A3 focused verification and track corrected source gate'),('push','origin','codex/p5-e0-guardrails')]:run(e0tree,*args)
rec['main_pointer']=git(root,'rev-parse','HEAD');rec['E0_doconly_head']=git(e0tree,'rev-parse','HEAD');assert git(e0tree,'diff','--name-only','f1cc6e6f79963991aa279737434a4f81d2a0a076','HEAD').splitlines()==['docs/HANDOFF.md'];(out/'receipt.json').write_text(json.dumps(rec,indent=2)+'\n',encoding='utf-8');print(json.dumps(rec),flush=True)