from pathlib import Path
import hashlib,json,subprocess
root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024';out=base/'image-v4-fixture-source-application';out.mkdir(exist_ok=False);p6=root/'.claude/worktrees/kimi-p6-chatgpt';q=base/'p6-image-helper-candidate-v4/proof'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=t,text=True,encoding='utf-8').strip()
ready=q/'source-ready.json';assert sha(ready)=='460ff2d0833592aaad77f07f32fa6656e4a268704ea2ef45d35c8ed9cc9661d6';r=json.loads(ready.read_text(encoding='utf-8'));name='tests/unit/deploy/test_brain_spawn_helper.py';test=p6/name;assert sha(test)=='1c1c320ae41bbc99f5044e6cd6379694540dba51c060810f3d2cbb7f0bb367e1';assert sha(p6/'deploy/router/brain_spawn_helper.py')==r['unchanged_producer']['sha256'];assert sha(Path(r['files'][name]['path']))==r['files'][name]['sha256'];(out/'test.before.py').write_bytes(test.read_bytes())
roots=[p6,root,Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO'),root/'.claude/worktrees/codex-p5-e1-vocabulary',root/'.claude/worktrees/codex-p5-e0-guardrails',root/'.claude/worktrees/codex-kr6-public-foundation'];updates=[]
for i,t in enumerate(roots):
 assert not git(t,'status','--porcelain');p=t/'docs/HANDOFF.md';old=p.read_bytes();s=old.decode('utf-8');(out/f'{i}.HANDOFF.before.md').write_bytes(old);hist=s.index('## Historical Now checkpoint before');n=s[:hist];tail=s[hist:];a=n.index('- **Phase6 / PR13:**');b=n.index('- **PR10:**',a)
 n=n[:a]+'''- **Phase6 / PR13:** retained server65/raw7d379cc0/all1360 and prior149/8/70/145/97/2327.
  IMAGE helper source1e00ebf3/testV3 1c1c320a applied269ed3c6, MVdeltaCLOSEDf09d6eca.
  Actual ordinary21+UTF8=22PASS0skip/source21053ed5/all1362/rawe2b64524. Original pre-Docker
  mismatch0tests corrected exact55CRLF->GitLF/JSONequal/oldbytes retained, no newblob changes.
  First rootnative V3 RED9a712326/all1362unchanged/0witnesses: RO/src ancestor unprotected.
  V4 fixture-only test3492895b/ready460ff2d0 now SOURCE-APPLIED on SAMEPR13. Exact original
  helper bytes copied to exclusive rootprotected/run snapshot and genuinely imported there,
  proving actualmodulefilename/specorigin/codefilename/bytes; childbridge uses actualfile.
  No mockedfilename/UID/checks, no sourcechmod, no productionguard/SF1policy relaxation.
  Helper1e00ebf3/ordinary21AST+decorators/exact16rootIDbuilder+command unchanged; staticRuff/
  format1+actualWTshadowmypy1GREEN. Retain actual22 qualified for ordinaryunchangedcontrols;
  retry only genuinelyfailed rootfixture on frozen V4/newplan. ROOTsupplement16 stillPENDING.
  Existing harnessdc4d5a6c/sameimage/limits/slots/user0explicit; defaultgateuid1000 unchanged.
  Publicproduction entryHELD/fourpinsUNKNOWN. SF1/charter/attestation/authorityledger/
  toolobserver/context/remainingproviders/fullIMAGE/P6 OPEN; accounts/router deferred.
'''+n[b:]
 ls=n.splitlines();ix=[j for j,x in enumerate(ls) if x.startswith('| Phase6 IMAGE privileged spawn helper |')];assert len(ix)==1;v=ls[ix[0]].split('|');v[3]=' Actualordinary22PASS e2b64524/source21053/all1362; V3rootRED9a712/0witness preserved. V4test3492895b/read460ff2d0 SOURCE-APPLIED rootprotected/run realimport; producer1e00/ordinary21AST/exact16IDs unchanged. Rootnative retryonlyafterfreshfreeze/plan; no22/65/149replay or fullIMAGE/SF1 claim. ';ls[ix[0]]='|'.join(v);n='\n'.join(ls)+'\n';s=n+tail
 if t==p6:test.write_bytes(Path(r['files'][name]['path']).read_bytes())
 assert p.read_bytes()==old;p.write_bytes(s.encode('utf-8'));paths=['docs/HANDOFF.md',name] if t==p6 else ['docs/HANDOFF.md']
 for a in [('diff','--check','--',*paths),('add','--',*paths),('commit','-m','test: load IMAGE native fixture from protected source snapshot' if t==p6 else 'docs: record IMAGE protected fixture source correction')]:subprocess.run(['git','-c','core.fsmonitor=false',*a],cwd=t,check=True)
 branch=git(t,'branch','--show-current');updates.append({'branch':branch,'head':git(t,'rev-parse','HEAD')});(out/'receipt.json').write_text(json.dumps({'ready':sha(ready),'test':r['files'][name]['sha256'],'producer':r['unchanged_producer']['sha256'],'updates':updates,'ordinary':'22PASS retained ASTexact','rootnative':'V3RED0witness ->V4pending'},indent=2)+'\n',encoding='utf-8');subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=t,check=True)
print(json.dumps({'updates':updates,'V4source':'applied','native':'ROOTpending;ordinary22qualifiedretained'}),flush=True)