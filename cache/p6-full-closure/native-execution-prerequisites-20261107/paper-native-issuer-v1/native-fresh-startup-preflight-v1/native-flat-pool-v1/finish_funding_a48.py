from pathlib import Path
import hashlib
import json
import subprocess
import re

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q=Path(__file__).parent/'funding-dep-a48'
def git(*args):return subprocess.run(['git',*args],cwd=W,check=True,capture_output=True).stdout
before=json.loads((Q/'BEFORE.json').read_text(encoding='utf-8'))
assert git('rev-parse','HEAD').decode().strip()==before['ours']
assert git('rev-parse','MERGE_HEAD').decode().strip()==before['theirs']
assert not git('ls-files','-u')
incoming={r['path'] for r in before['supplier_paths'] if r['path'].startswith(('src/','tests/'))}
for row in before['supplier_paths']:
    if row['path'] in incoming:
        assert hashlib.sha256((W/row['path']).read_bytes()).hexdigest()==row['sha256'],row['path']
for path,sha in before['own_src_before'].items():
    if path not in incoming:
        assert hashlib.sha256((W/path).read_bytes()).hexdigest()==sha,path
hf=W/'docs/HANDOFF.md';raw=hf.read_bytes();(Q/'AUTO_MERGED_HANDOFF_BEFORE.bin').write_bytes(raw)
text=raw.decode('utf-8')
old=re.search(r'^E11 SAME149 financial WIP3 productb431.*?(?=\r?\n\r?\n)',text,re.M|re.S);assert old
now=('E11 SAME149 ordinary development dependency a48a784020c53a47e467674c2c91c4ead43a70be merged from273 ancestor into fbb after detached native19 launch. No conflicts; allincoming2product+3test modules exacta48 and ALLother ownsrc retained. Incomingproduct exacte01: actual healthy HTTPX2/WS/SystemClock funding pair+unrelatedtop/copy refusal and4connection/error/CAS controls+16domain cases passed (21); shared-budget fixture-only expectation correcteda48, remaining22negatives/currentaffected gates still OPEN, not wholefundingcredit. Actual own nativeARM b4313PASS then fbb7PASS =10distinct retained/no replay; prior maker bid99/ask99 setup fixed and maker nowPASS. Native19 then stopped on mixed-policy test raw-field reconstruction: validated PaperSteps mappingproxy rejected before intended mixed-mode guard; originalpayload/result retained, Root authorized narrow originalJSON codec fixture repair next, failed1+11unrun ONLY12. Current ownfinancial Product b431 otherwise unchanged: closed genuine Source/once-open Store/Runtime/originalVenue GENESIS before unchanged nativeRisk, actualfundingcut-beforeTransition, physicalaccounting beforepostcheck, noCorewaitinsidePaperFULL. Healthy ownSource/GR1/current/cancel/FULL controls remain OPEN and can now be authored on genuine incoming healthywire facts; Rootowns finalPAPERClock/market/ENTRY bridge+descriptor fixes, own Runtime/FinancialSource lease unchanged. Profile isolatedARM31 source3exact78 boundedreuse remains; no104/fullphaseupgrade. Previousfbb currentPG169GREEN/CLEAN receipt611 held historical beforedependency; jointpackageinputs nowchanged require fresh defaultPG/affectedqualification after fixture repair. Source-review/fullnative/fullgates/main/deploy/whole5/6 OPEN; no new usercapitaldecision.')
text=text[:old.start()]+now+text[old.end():]
lines=text.splitlines(keepends=True);idx=[i for i,s in enumerate(lines) if s.startswith('| P5 MV20 native PAPER profile DATA |')];assert len(idx)==1
nl='\r\n' if b'\r\n' in raw else '\n'
lines[idx[0]]=('| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 | Ordinary a48 fundingdependency exact/allownsrc retained; actual healthyfunding21 bounded. Ownnative10distinctPASS retained; mixed-policy raw mappingproxy fixtureRED next JSONcodec repair +failed1/11unrun ONLY12. JointPG/healthyGR1/source-review/fullgates/whole5/6OPEN; Rootfinalclock/ENTRYdisjoint. |'+nl)
text=''.join(lines);hf.write_bytes(text.encode('utf-8'))
git('diff','--check');git('add','--','docs/HANDOFF.md')
git('commit','-m','Merge qualified native funding development producer into same PAPER startup work')
head=git('rev-parse','HEAD').decode().strip();assert not git('status','--porcelain')
parents=git('show','-s','--format=%P',head).decode().strip().split()
assert parents==[before['ours'],before['theirs']],parents
proof={'head':head,'parents':parents,'incoming_code_tests_exact':sorted(incoming),
       'other_src_retained_exact':len(before['own_src_before'])-len([p for p in incoming if p.startswith('src/')]),
       'conflicts':[],'native':'No run on this union; Root funding21 bounded/own10 bounded retained, mixed fixture failed+11 pending',
       'status':'DEVELOPMENT_DEPENDENCY_MERGE_NOT_ACCEPTANCE'}
(Q/'MERGE_PROOF.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
git('push','origin','codex/p5-native-paper-issuer')
print(json.dumps(proof,indent=2))
