from pathlib import Path
import hashlib,json,subprocess,re
R=Path('C:/Users/NSDAA/CRYPTO'); B=R/'.cache/continuation-20261024'; O=B/'e0-final-acceptance-and-merge';sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def g(*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=R,text=True,encoding='utf-8').strip()
v=json.loads((O/'GitHub-merged-readback.json').read_text(encoding='utf-8'));M=v['merge_commit_sha'];assert v['merged'] and v['state']=='closed' and M=='32df6e5ed727be14307264a5188d96c677b913c9';assert g('rev-parse','HEAD')==M and not g('status','--porcelain')
p=R/'docs/HANDOFF.md';raw=p.read_bytes();s=raw.decode('utf-8');i=s.index('## Historical Now checkpoint before');cur,tail=s[:i],s[i:]
cur=cur.replace('PR14 استوفى قبول E0 وجارٍ دمجه،','PR14 دُمج رسميًا بعد اكتمال قبول E0،',1)
pat=r'^- \*\*E0 FORMALLY ACCEPTED / PR14 READY:\*\*.*?(?=^- \*\*|^## |\Z)'
new='''- **E0 FORMALLY ACCEPTED / PR14 ACTUALLY MERGED:** expectedhead528abcec ordinarymerge
  32df6e5ed727be14307264a5188d96c677b913c9; GitHubmergedtrue/stateclosed17:26:54UTC,
  canonicalreceivedactualmerge. Sourcef1cc/all1312/ZIP420b/raw2755strict35397PASS eachA/B,
  0failerrorSkip; Ruff/format992/mypy968/28contracts/locksGREEN;53776CONSUMED. Finalbatch
  d0d72c91CLOSED0 +all5causalmutants56f6qualified. ROOTacceptance14627ef1/readbacksaved
  e0-final-acceptance-and-merge/. Final528abcec changed4DOCSonly, userdecisionbytesexact;
  no product/test/gate/fixture/lockdelta. ClosedPR14treeFROZEN, no newcommits. NextPR15
  accepteddependency+prepared8campaign/finalgate; E0complete, fullPhase5stillOPEN.
'''
cur,n=re.subn(pat,new,cur,count=1,flags=re.M|re.S);assert n==1
cur=cur.replace('PR14acceptedreadyfor\n  expectedheadmerge; thenPR15E0dependency/campaign/finalgate.','PR14actuallyMERGED32df6; continue\n  PR15E0dependency/campaign/finalgate.',1)
lines=cur.splitlines()
for j,line in enumerate(lines):
 if line.startswith('| ') and any(line.startswith('| '+t+' |') for t in ['P5 E0 Linux CORE A3 signer baseline reconciliation','PR10+PR14 final independent integrated reviews']):
  x=line.split('|');x[3]=' CLOSED E0formalacceptance14627ef1/f1cc1312ZIP420b/fullstrict35397eachGREEN2755/finald0d72c91/all5mutants56f6. ActualPR14head528abcec MERGED32df6e5ed/GitHubtrue/canonicalreceived; tasktreeFROZEN/no replay. ';lines[j]='|'.join(x)
row='| AI account official status verification | win-naji; Codex01a16a93 ROOT/provider_final_review | ACTIVE userdoesnotknowsigninlocation. OfficialCodexstatus confirmsChatGPT onroutertrader+Windows; Claude authstatusfalse/none bothcontexts. Grok/Kimi/Copilot/AGY notyetconfirmed; installation/catalogue isnotauthproof. No credentialfiles/login/logout/inference. |'
assert not any(x.startswith('| AI account official status verification |') for x in lines);ix=lines.index('|---|---|---|');lines.insert(ix+1,row);cur='\n'.join(lines)+'\n';assert p.read_bytes()==raw;p.write_bytes((cur+tail).encode('utf-8'))
claimdir=B/'p6-tool-watch-root-metadata-claim';claimdir.mkdir(exist_ok=False);claim={'owner':'Codex01a16a93 ROOT/win-naji','task':'coherentadoptionofobserverkernel','worktree':str(R/'.claude/worktrees/kimi-p6-chatgpt'),'branch':'kimi/p6-chatgpt-provider','ROOT_edit_only':['tests/architecture/rules/scope_sb.py','src/trader_safebox/data/MANIFEST.toml','docs/HANDOFF.md'],'source_author_frozen':'handoff_audit NEW2ready96d8/00c381/4d781','scope':'oneexactimports socketSCOPE-NET grant foractualAF_UNIXcontrol peer/check/shutdown only SI6A4.7; exactly2newFILEmanifestrows; alloldgrants/restrictedrows/manifestbytes retained','blocked':'noS09fixture/AttestFrame/pin/productiongrant/accounts/paidcalls/LIVE'};(claimdir/'claim.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
mem=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md');old=mem.read_text(encoding='utf-8');anchor=old.index('name: pr-workflow');mem.write_text('---\n\n## 2026-10-25 current: E0FORMALACCEPTED/PR14MERGED32df6; AIauthauditactive\n\nClosedPR18+PR10+PR14tasktreesFROZEN; canonicalmainactualmerge32df6. CurrentHANDOFFis authoritative; no oldgates/mutations replay. ROOTmetadataownershipp6-tool-watch-root-metadata-claim publishedbeforeedit.\n\n'+cur[cur.index('## Now '):cur.index('## Work board')]+old[anchor:],encoding='utf-8')
subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=R,check=True);subprocess.run(['git','diff','--check','--cached'],cwd=R,check=True);subprocess.run(['git','commit','-m','Record verified E0 merge and next parallel task ownership'],cwd=R,check=True);subprocess.run(['git','push','origin','main'],cwd=R,check=True);print(json.dumps({'main':g('rev-parse','HEAD'),'merge':M,'claim_sha256':sha(claimdir/'claim.json'),'memory_sha256':sha(mem)}))
