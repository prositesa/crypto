from pathlib import Path
import subprocess,json,hashlib,re
canon=Path('C:/Users/NSDAA/CRYPTO');repo=canon/'.claude/worktrees/p6-trade-join-01a20b61';area=canon/'.cache/integration/p6-trade-market-01a20b61';main='be353ae81f37a53063af8b1cefb7f4c658c60d03'
records=[]
for name in ['docs/HANDOFF.md','docs/spec/mistakes-ledger.md']:
 p=repo/name;s=p.read_text(encoding='utf-8');pattern=re.compile(r'^<<<<<<< HEAD\n(.*?)^=======\n(.*?)^>>>>>>> '+main+r'\n',re.M|re.S)
 chunks=[]
 def combine(match):
  ours,theirs=match.group(1),match.group(2);chunks.append((ours,theirs));return ours.rstrip()+'\n\n'+theirs
 out,n=pattern.subn(combine,s)
 if n!=2 or any(x in out for x in ['<<<<<<< HEAD','=======\n','>>>>>>> '+main]): raise RuntimeError('Preserve unexpected conflict structure '+name)
 for ours,theirs in chunks:
  if ours.rstrip() not in out or theirs not in out: raise RuntimeError('Historical conflict side lost '+name)
 records.append({'path':name,'conflicts':n,'both_complete_sides_preserved':True,'sides':[{'ours_sha256':hashlib.sha256(a.encode()).hexdigest(),'theirs_sha256':hashlib.sha256(b.encode()).hexdigest()} for a,b in chunks]})
 p.write_text(out,encoding='utf-8',newline='\n')
m=json.loads((area/'delivery-v2/manifest.json').read_text(encoding='utf-8'));source_pins=[]
for row in m['files']:
 if row['path'].startswith('src/'):
  got=hashlib.sha256((repo/row['path']).read_bytes()).hexdigest()
  if got!=row['sha256']: raise RuntimeError('Product15 byte changed during main merge '+row['path'])
  source_pins.append({'path':row['path'],'sha256':got})
base='6b09955d0baa8c5b7ca8f21f6a10afcd3f44bc5b'
mergebase=subprocess.run(['git','-C',str(repo),'merge-base',base,main],check=True,capture_output=True,encoding='utf-8').stdout.strip()
introduced=subprocess.run(['git','-C',str(repo),'diff','--name-status',mergebase,main,'--','src','scripts','tests','deploy','pyproject.toml','.github'],check=True,capture_output=True,encoding='utf-8').stdout
(area/'main-introduced-source-paths.txt').write_text(introduced,encoding='utf-8',newline='\n')
proof={'pinned_main':main,'producer_before_merge':'d9d6892068b97d89063cfbd0caff87b9124a4f06','qualification_base':base,'main_merge_base':mergebase,'source15_all_byte_identical_to_reviewed_packet':source_pins,'documentation_union':records,'main_introduced_source':introduced.splitlines(),'source_delta_policy':'Official pre-gate against6b includes actual schema/metadata prerequisite+producer and all affected importers, with introduced main inputs examined; never substitute old main base or claim fullP5qualification.'}
(area/'main-adoption-audit.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8',newline='\n')
p=repo/'docs/HANDOFF.md';s=p.read_text(encoding='utf-8');line='- **P6-TRADE-PINNED-MAIN-JOIN-20261124:** ordinary merge pinnedmain be353ae81f37a53063af8b1cefb7f4c658c60d03 after killed wiringmutant; only two HF/two ledger conflict blocks resolved by retaining both complete historical sides. All15 product afterbytes still match immutable943ff761; Rootcbc metadata test retained. Main introduces AUTOSTART docs/service shell, router_autostart_image.py/router_test_image.py and two test/support files; no trader product/15callee change from main. Actual delta/audit in main-adoption-audit.json; qualifyingBASE stays P5carrier6b09955d0baa8c5b7ca8f21f6a10afcd3f44bc5b, covers joined schema/metadata15+producer15+affected importers and relevant introducedsource. Official full pre-gate selection is delivered BEFORE heavyB/A; no manual scope guess or closedP5 claim. Main current Source7 truthful3355PASS/1FAIL debt/Schema7GREEN/current P6native targettest retained; no heavy/runtime/native job launched by this merge.\n\n';p.write_text(s.replace('# HANDOFF: current work\n\n','# HANDOFF: current work\n\n'+line,1),encoding='utf-8',newline='\n')
# Exact incoming main paths plus the two explicitly resolved histories are the only merge-stage paths.
staged=subprocess.run(['git','-C',str(repo),'diff','--cached','--name-only'],check=True,capture_output=True,encoding='utf-8').stdout.splitlines()
files=sorted(set(staged)|{'docs/HANDOFF.md','docs/spec/mistakes-ledger.md'})
subprocess.run(['C:/Python314/python.exe','-I',str(canon/'_wf/codex-01a20b61/checked_commit.py'),'--repo',str(repo),'--message','merge(p6): join pinned main with producer and ledger custody','--push','HEAD:codex/p6-trade-join-01a20b61',*files],check=True,encoding='utf-8')
print(json.dumps({'merge_paths':files,'source15_byte_held':True}),flush=True)
