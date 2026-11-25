from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
import hashlib,importlib.util,json
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO');C=Path('C:/Users/NSDAA/CRYPTO');A=C/'.cache/integration/p5-continuity-20261124';BASE='35b0ef61606bbbaebb6bd869649ca50a828c9e66';CODE='b5ca93a31c0249d96d196c17d74c89c1da0955a8';D=A/'main-integration-b5ca93-20261125'
def mod(name,path):
 s=importlib.util.spec_from_file_location(name,path);o=importlib.util.module_from_spec(s);s.loader.exec_module(o);return o
g=mod('resolve_current_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py');c=mod('resolve_current_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==BASE;main=g.git(R,'rev-parse','MERGE_HEAD')
conflicts=g.git(R,'diff','--name-only','--diff-filter=U').splitlines();assert conflicts==['docs/HANDOFF.md','docs/spec/mistakes-ledger.md','docs/spec/readme-answers.md'];D.mkdir(exist_ok=False)
pending={};proofs={}
for rel in conflicts:
 raw=(R/rel).read_bytes();p=D/'original-conflicts'/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
 for stage in (1,2,3):
  b=g.runner(['git','-C',str(R),'show',f':{stage}:{rel}']).stdout;p=D/f'stage{stage}'/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
 state='outside';output=[];blocks=[]
 for line in raw.decode('utf-8').splitlines(keepends=True):
  v=line.rstrip('\r\n')
  if v=='<<<<<<< HEAD':assert state=='outside';state='root';blocks.append({'root':[],'main':[]})
  elif v=='=======':assert state=='root';state='main'
  elif v=='>>>>>>> origin/main':
   assert state=='main';state='outside'
   for side in (('main','root') if rel.endswith('mistakes-ledger.md') else ('root','main')):output.extend(blocks[-1][side])
  elif state=='outside':output.append(line)
  else:blocks[-1][state].append(line)
 assert state=='outside' and blocks
 seen=set();unique=[];dupes=[]
 for line in output:
  eligible=rel=='docs/HANDOFF.md' and line.startswith(('- **P5-', '- **P5 ', '- **PAPER LOCAL', '| P5-', '| Phase5 full closure |'))
  if eligible and line in seen:dupes.append(line);continue
  unique.append(line)
  if eligible:seen.add(line)
 assert Counter(output)==Counter(unique)+Counter(dupes)
 body=''.join(unique);assert not any(r.startswith(('<<<<<<< ','>>>>>>> ')) or r.rstrip()=='=======' for r in body.splitlines())
 pending[rel]=body.encode('utf-8');proofs[rel]={'sha256':hashlib.sha256(pending[rel]).hexdigest(),'conflict_blocks':len(blocks),'identical_p5_lines_deduplicated':len(dupes),'all_other_nonmarker_lines_preserved':True}
for rel,body in pending.items():
 assert (R/rel).read_bytes()==(D/'original-conflicts'/rel).read_bytes();(R/rel).write_bytes(body)
p=R/'docs/HANDOFF.md';old=p.read_text(encoding='utf-8');marker='- **P5 E19 REAL CHILD CLAIM, 2026-11-25:**';assert marker not in old
note=marker+' Root Codex01a20925 / win-naji claims original E19 missing real-child acceptance under existing Phase5 ownership: tests/sim currently has only __init__.py and tests/integration/execution is absent in tracked current source; existing H2 explicitly says its200 loop uses in-process SimulatedCrash, not required actual child SIGKILL. Reuse existing E6 FakeBinance, actual FULL DbJournal/ExecEngine, native transport and pidfd helpers; implement original parent-loopback venue/child kill+new child recovery, original crash points/200 H2 coverage and campaign exits without relabeling old model tests. CACHE source authoring initially; no general file lease or runtime outside Root toolchain. Existing COPY/real store/5s6s/secret/LIVE rules remain. Full Phase5 closure includes this original unmet acceptance, not only the currently repaired default cases.\n\n'
old=old.replace('- **Current P5 source:**',note+'- **Current P5 source:**',1);p.write_text(old,encoding='utf-8',newline='\n')
for rel,prefix in [('docs/HANDOFF.md','- **Current P5 source:**'),('docs/evidence/phase-5/report.md','Current checkpoint (')]:
 p=R/rel;t=p.read_text(encoding='utf-8');rows=t.splitlines(keepends=True);i,=[i for i,r in enumerate(rows) if r.startswith(prefix)];rows[i]=rows[i].rstrip()+' Latest main integrated BEFORE next certificates: source/scripts unchanged, two upstream recorder regression test files included; three docs conflicts preserve both sides and only identical P5 lines deduplicate. Original E19 parent-loopback/real-child kill and campaign exits remain unmet, explicitly claimed alongside current repairs; no wholephase claim.\n';p.write_text(''.join(rows),encoding='utf-8',newline='\n')
g.git(R,'add','--',*conflicts,'docs/evidence/phase-5/report.md');assert not g.git(R,'diff','--name-only','--diff-filter=U')
files=g.git(R,'diff','--cached','--name-only').splitlines();assert not g.git(R,'diff','--cached','--name-only','--','src','scripts')
expected=['tests/unit/scaffold/test_tape_statistics_focus.py','tests/unit/scaffold/test_venues_fullspeed.py'];assert g.git(R,'diff','--cached','--name-only','--','tests').splitlines()==expected
c.pipeline(R,'Merge main before Phase 5 certificates and preserve all coordination additions',files,None,g.runner,expected_head=BASE)
head=g.git(R,'rev-parse','HEAD');parents=g.git(R,'show','-s','--format=%P',head).split();assert parents==[BASE,main]
paths=g.git(R,'diff','--name-only',CODE,head,'--','src','tests','scripts').splitlines();assert paths==expected
proof={'base':CODE,'head':head,'main_parent':main,'clean':not g.git(R,'status','--porcelain'),'paths':[{'path':n,'sha256':hashlib.sha256((R/n).read_bytes()).hexdigest()} for n in paths],'docs_resolution':proofs,'runtime':False,'phase_acceptance':False};(D/'adopted-union-source-proof.json').write_text(json.dumps(proof,indent=2)+'\n')
p=A/'current-v7.json';v=json.loads(p.read_text());assert v['p5_current_root_code_head']==CODE;v.update(p5_root_head=head,p5_current_root_code_head=head,p5_late_main_integration_union=proof,updated_utc=datetime.now(timezone.utc).isoformat());v['p5_carrier_pr'].update(head=head,push_state='COMMITTED_PUSH_PENDING');v['p5_current_source_review'].update(current_head=head,status='SOURCE_UNCHANGED_C0_REUSED_MAIN_TEST2_OWNER_EVIDENCE_PENDING');p.write_text(json.dumps(v,indent=2)+'\n')
g.runner(['git','-C',str(R),'push','origin','HEAD:claude/p5-path-merge']);v=json.loads(p.read_text());v['p5_carrier_pr']['push_state']='PUSHED';p.write_text(json.dumps(v,indent=2)+'\n');print(json.dumps({'head':head,'main':main,'parents':parents,'new_tests':2,'source_unchanged':True,'conflicts_resolved':3,'phase_acceptance':False}))
