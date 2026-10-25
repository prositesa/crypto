from pathlib import Path
import hashlib,json,subprocess
root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024';out=base/'image-v5-causal-fix-and-l7-required2-acceptance';out.mkdir(exist_ok=False);p6=root/'.claude/worktrees/kimi-p6-chatgpt';q=base/'p6-image-helper-candidate-v5/proof';sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();ready=q/'source-ready.json';assert sha(ready)=='d85f09e015d490a3ad3a1b62751b1ed59c5c0e2e3b7ad2ebfe15a55b3d8e5c20';r=json.loads(ready.read_text(encoding='utf-8'));name='tests/unit/deploy/test_brain_spawn_helper.py';v=r['files'][name];assert sha(p6/name)==v['before_sha256'] and sha(Path(v['path']))==v['sha256'];assert sha(p6/'deploy/router/brain_spawn_helper.py')==r['unchanged_producer_sha256'];assert sha(base/'linux-l7-causal-controls/ROOT-required2-accepted.json')=='a652178aeb4a52c4dc704c7170a8f844f7a78c91c1566edb6e4cced957744c2e';(out/'test.before.py').write_bytes((p6/name).read_bytes())
roots=[p6,root,Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO'),root/'.claude/worktrees/codex-p5-e1-vocabulary',root/'.claude/worktrees/codex-p5-e0-guardrails',root/'.claude/worktrees/codex-kr6-public-foundation'];updates=[]
for i,t in enumerate(roots):
 assert not subprocess.check_output(['git','-c','core.fsmonitor=false','status','--porcelain'],cwd=t,text=True).strip();p=t/'docs/HANDOFF.md';old=p.read_bytes();s=old.decode('utf-8');(out/f'{i}.HANDOFF.before.md').write_bytes(old);hist=s.index('## Historical Now checkpoint before');n=s[:hist];tail=s[hist:]
 n=n.replace('مكوّن IMAGE قيد إصلاحات التنظيف ثم الفحص الفعلي','مكوّن IMAGE أضيف ونجح22اختبارًا؛ تصحيح تجهيز فحص صلاحياته جارٍ')
 n=n.replace('Required causal controls and ONE final independent integrated PR18 review remain OPEN.','Required TWO causal controls now ACCEPTED below; finalreview oneP2/strictgate remain OPEN.')
 n=n.replace('Source review awaits that witness to close its one finding;\n  whole acceptance also needs strict60586 and two actualL7mutations. No false fullGREEN.\n  Required2 catalogueeea1817e preparedbundle87d26c3f; frozenbundle\'s own host run24402 ACTIVE,\n  onlytwo named baseline/mutant/restored selectors. Prior wronghost/bundlepath invocation','Source review awaits that witness to close its one finding;\n  whole acceptance also needs strict60586. Required2 actualmutations now ACCEPTED: report\n  a652178a/ROOT-required2-accepted.json, rawcontainer9aa6b13a/e137/all1296+ZIPunchanged.\n  Exact designated callAssertionErrors: actualentrywin32cred/guard274, actualsecondnative\n  Grant/len2/architecture504; twofreshbaselinePASS+twomutantFAIL+tworestoredPASS,\n  distinctPIDs17,19,21,23,25,27/profileunchanged/privatecopiesrestored. No Phase4/H4credit.\n  Required2 catalogueeea1817e/preparedbundle87d26c3f retained. Prior wronghost/bundlepath invocation')
 a=n.index('- **Phase6 / PR13:**');b=n.index('- **PR10:**',a)
 n=n[:a]+'''- **Phase6 / PR13:** server65/raw7d379cc0/all1360 and prior149/8/70/145/97/2327 retained.
  Actual ordinary21+UTF8=22PASS0skip/source21053ed5/all1362/rawe2b64524. V3rootRED9a712326
  protectedsource location repaired by V4 real rootprotected/run import. V4rootRED5a6968e8
  then first-control-only diagnostic279a1cdf/source5068088/all1362unchanged proved native
  EXITED/wait_status256/exit1, real1120clientSTDIOreceived, syntheticCLI stderr600B exact
  PermissionError: attempted Path(inputs).parent.iterdir() on deliberately root0711parent.
  This is fixturebug, not productpermissionfailure. V5testd863aa5c/readyd85f09e0 now
  SOURCE-APPLIED: onlyfakeCLI dirs comprehension statsknown('in','tmp','cwd') paths.
  Parentremains0711, producthelper1e00ebf3/permissions/16nativeassertions+IDs+command/
  protectedloader/ordinary21AST exact. Ruffformat1+actual354-pinshadowmypy1GREEN.
  Retain qualifiedordinary22; no22/65/149replay. FreezeV5+exact16plan thenROOTnativeonce
  afteractualcausalfix. OriginalREDs/packet immutable; no passed16 count beforeterminalwitness.
  PublicproductionentryHELD/fourpinsUNKNOWN, sameimage/limits/slots/root-onlysupplement,
  normalgateUID1000 unchanged. SF1/charter/attestation/authorityledger/toolobserver/context/
  remainingproviders/fullIMAGE/P6 OPEN. No accounts/router/deployment/LIVE authority.
'''+n[b:]
 a=n.index('- **NEXT:**');b=n.index('## Work board (',a);n=n[:a]+'''- **NEXT:** CORE10000 witnessV1 nlink1 assumption caught BEFOREnative: product intentionally
  hardlinks eachmanagedbackup. KR4V2 corrects witness-only regular/owner600/nlink>=1 plusfinal
  exactmanagedinode/path-count check; nonce/domain/generation/10000 unchanged. Runonce afterready.
  Freeze V5 IMAGE andrun failedroot16 aftercausalfixturefix. Keepstrict60586; ARM1321,
  required2actualmutations,ordinary22+previous components acceptedqualified, no replay.

'''+n[b:]
 states={'Phase6 IMAGE privileged spawn helper':' SOURCE V5testd863aa5c/readyd85f09e0 APPLIED: onlyfakeCLIstatknown3paths through0711parent. Actualdiagnostic279a1 proved nativeexit1/PermissionErrorfromparentenumeration; V4RED5a6968 retained. Helper1e00/16IDs+assertions+ordinary21AST exact; 22PASS e2b64524 retainedqualified. ROOT16 afterfreshfreeze/plan NEXT; no fullIMAGE/SF1. ', 'L7 required causal controls':' ACCEPTED actualrequired2 e137/all1296+ZIPunchanged; ROOTprimaryreporta652178a/rawcontainer9aa6b13a/bundle87d26c3f. Designatedrealcallassert274win32cred and504secondGrantlen2,2baselinePASS+2mutantFAIL+2restoredPASS/6freshPIDs/profileexact/privatecopiesrestored. NoPhase4replay/optional5mandatorycount. ', 'Linux L7 strict gate retirement':' Strictjudge92PASS14372bd4/alltypes959actualstricttoolGREEN/23contracts/ruff/format/lock. RequiredactualtwoL7mutations ACCEPTEDa652178a, ARM1321PASSe511513c/all1296. Strictgate60586RUNNING; finalreviewoneP2nonce10000 OPEN. ', 'L6 10000 actual writes / nonce acceptance':' Claimfbcc26ae RELEASED9af96d60; KR4witnessV1f65c/staticGREEN/native0 preserved. ROOTcaught wrongnlink1 testassumption beforeexecution (legitimateproductmanagedhardlinks); V2witness-only correctionACTIVE. Full10000/nonce/generation/readback unchanged, no oldproof donation/sourcefixclaim. '}
 ls=n.splitlines()
 for task,state in states.items():
  ix=[j for j,x in enumerate(ls) if x.startswith('| '+task+' |')];assert len(ix)==1,task;vparts=ls[ix[0]].split('|');vparts[3]=state;ls[ix[0]]='|'.join(vparts)
 n='\n'.join(ls)+'\n';assert p.read_bytes()==old
 if t==p6:(p6/name).write_bytes(Path(v['path']).read_bytes())
 p.write_bytes((n+tail).encode('utf-8'));paths=['docs/HANDOFF.md',name] if t==p6 else ['docs/HANDOFF.md']
 for args in [('diff','--check','--',*paths),('add','--',*paths),('commit','-m','test: inspect known IMAGE fixture paths without parent enumeration' if t==p6 else 'docs: accept L7 causal controls and record IMAGE causal fixture fix')]:subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=t,check=True)
 branch=subprocess.check_output(['git','branch','--show-current'],cwd=t,text=True).strip();head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=t,text=True).strip();updates.append({'branch':branch,'head':head});(out/'receipt.json').write_text(json.dumps({'updates':updates,'V5ready':sha(ready),'V5test':v['sha256'],'required2':'ACCEPTEDa652178a/9aa6b13a','IMAGEcause':'279a1cdf genuinefixturePermissionError','nonce':'V1nlinkassumptionfixedbefore0native;V2pending'},indent=2)+'\n',encoding='utf-8');subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=t,check=True)
print(json.dumps({'updates':updates,'V5':'applied/root16NEXT','L7required2':'ACCEPTED'}),flush=True)