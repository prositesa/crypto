import hashlib,json,pathlib,subprocess,sys
sys.stdout.reconfigure(encoding='utf-8')
ROOT=pathlib.Path('C:/Users/NSDAA/CRYPTO');WT=ROOT/'.claude/worktrees/wf_9d669769-6a3-9';E=ROOT/'.cache/p6-full-closure/r12-root-cancel-witness-20261031/files/v4'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*a):return subprocess.check_output(['git',*a],cwd=WT).decode().strip()
def run(*a):subprocess.run(a,cwd=WT,check=True)
assert git('rev-parse','HEAD')=='941bb6e85194a5df44ede2444c1811e1298d0a23' and not git('status','--porcelain')
assert sha(E/'READY.json')=='6d0d42e0022a5e2806b5eb2fa32a5afd776f1a0137de0910eca376f316f49692'
r=json.loads((E/'READY.json').read_text(encoding='utf-8'));req=json.loads((E/'requirements.json').read_text(encoding='utf-8'))
for name,pin in r['artifacts'].items():assert sha(E/name)==pin,name
name='tests/unit/deploy/test_brain_status_cancel_native.py';p=WT/name;assert sha(p)=='45653093281e3c32dd7299febae9613f460b0194eac5174d2896f08b34594aad'
for n,pin in req['expected_critical_pins'].items():
    if n!=name:assert sha(WT/n)==pin,n
p.write_bytes((E/'test_brain_status_cancel_native.py').read_bytes())
run(str(ROOT/'.venv/Scripts/ruff.exe'),'check','--no-cache',name)
run(str(ROOT/'.venv/Scripts/ruff.exe'),'format','--check','--no-cache',name)
h=WT/'docs/HANDOFF.md';raw=h.read_bytes();t=raw.decode('utf-8')
prefix='| P6 IR26 actual Root cancellation witness |'
old=next((x for x in t.splitlines() if x.startswith(prefix)),None)
row='| P6 IR26 actual Root cancellation witness | ROOT01a187fc / win-naji; same author v4 completed | v4 source dbf13831 ADOPTED from immutable READY6d0d42/allcriticalpins held; actual-main scoped Ruff/format GREEN. Closed peer class/context/framing diagnostics and actual FD/nochild/ECHILD/path/shared-held-file safety fence allow at most second original retained case; any original error remains failure. All original Root/UNKNOWN/EOF/terminal guards and old success conjunctions exact. V1-v3 actual failures remain RED; VOLUME3 only prep/resource/cleanup qualified. NEXT pure freeze/bind and ONE bounded native diagnostic, then same integrated review; no Rootpositive/factory/ARM/P0/phase claim. |'
if old:t=t.replace(old,row)
else:
    anchor='| Phase 5 full closure |';i=t.index(anchor);t=t[:i]+row+'\n'+t[i:]
now=next(x for x in t.splitlines() if x.startswith('- **P6 integrated startup CURRENT CLAIM'))
new='- **P6 integrated startup CURRENT CLAIM (ROOT01a187fc / win-naji; PR48):** OPEN, parallel5+6 then saved7/8. Runtime02cd/source79f and test8458 failedchanged24PASS/source review9d824 CLOSED0 retained. IR26 actual first/DIAG2/VOLUME3 RED preserved; latest peer EOF/framing failure remains before product, prep/resource/cleanup proved only. v4 dbf13831 now ADOPTED/READY6d0d42/allcriticalpins held: closed peer class/context/framing diagnostics plus strict actual safe retained-second-case fence; original Root/UNKNOWN/EOF/success guards exact. NEXT PURE freeze/bind/one actual diagnostic/same review, then actual measured STATUS identity+currentHELLO/Runner/factory/portal/accounts/CLI/wheel/signedimages/CoreUID/RO/ARM/P0/fullgates/mutations/SIZE/review/verifiedmerges/release/deploy/laptop-off/SI9. P0 hardware kit/image33cbd ready/human-only step pending; no hardwareacceptance. Known readonly helper-test mypy5 errors preserved as debt after witness. No false ACK/LIVE/paid/secrets/user-only act waiver.'
t=t.replace(now,new);assert h.read_bytes()==raw;h.write_bytes(t.encode('utf-8'))
run('git','add',name,'docs/HANDOFF.md');run('git','diff','--cached','--check');run('git','commit','-m','test(p6): expose bounded peer failure before cancellation cleanup');head=git('rev-parse','HEAD');run('git','push','origin','HEAD:claude/p6-attestd-runkinds')
(E/'parent-adoption.json').write_text(json.dumps({'head':head,'source_sha256':sha(p),'allcriticalpins_held':True,'original_guards_held':r['guard_proof'],'native_executed':False,'original_v3_RED_preserved':True,'phase_closed':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'source_sha256':sha(p),'native_executed':False}))
