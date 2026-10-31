import ast,hashlib,json,pathlib,subprocess,sys
sys.stdout.reconfigure(encoding='utf-8');ROOT=pathlib.Path('C:/Users/NSDAA/CRYPTO');WT=ROOT/'.claude/worktrees/wf_9d669769-6a3-9';E=ROOT/'.cache/p6-full-closure/r12-root-terminal-cancel-20261031/files';C=E/'companion'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*a):return subprocess.check_output(['git',*a],cwd=WT).decode().strip()
def run(*a):subprocess.run(a,cwd=WT,check=True)
assert git('rev-parse','HEAD').startswith('9363c0d75') and not git('status','--porcelain')
assert sha(E/'READY.json')=='7508aca905a97d58e2bfb83947338d75c9eafb3e2952964e3c55543f5c98ff36'
assert sha(C/'READY.json')=='346a0a107156bfb27ed70dbb6003eebbd011fee91c068e6f25dc3d6b06553390'
r=json.loads((E/'READY.json').read_text(encoding='utf-8'));c=json.loads((C/'READY.json').read_text(encoding='utf-8'))
for base,obj in [(E,r),(C,c)]:
    for n,pin in obj['artifacts'].items():assert sha(base/n)==pin,n
helper='deploy/router/brain_spawn_helper.py';witness='tests/unit/deploy/test_brain_status_cancel_native.py';newtest='tests/unit/deploy/test_brain_terminal_control.py'
assert sha(WT/helper)==r['source_before'] and sha(WT/witness)=='dbf13831fb1717fcec182ddc7f2e7ac72adb036a3f848727eb7fef1b3abb9cb4' and not (WT/newtest).exists()
old=(WT/witness).read_bytes();new=(C/'test_brain_status_cancel_native.py').read_bytes();assert old.count(r['source_before'].encode())==1 and old.replace(r['source_before'].encode(),r['source_after'].encode())==new
assert ast.dump(ast.parse(old.decode('utf-8')).body[-1],include_attributes=False)==ast.dump(ast.parse(new.decode('utf-8')).body[-1],include_attributes=False)
req=json.loads((C/'requirements.json').read_text(encoding='utf-8'))
for name,pin in req['expected_critical_pins'].items():
    if name not in {helper,witness,newtest}:assert sha(WT/name)==pin,name
for cache,name in [(E/'brain_spawn_helper.py',helper),(E/'test_brain_terminal_control.py',newtest),(C/'test_brain_status_cancel_native.py',witness)]:
    raw=cache.read_bytes();tree=ast.parse(raw.decode('utf-8'))
    for n in ast.walk(tree):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize':
            names=ast.literal_eval(n.args[0]);assert 'request' not in ([v.strip() for v in names.split(',')] if isinstance(names,str) else names)
    (WT/name).write_bytes(raw)
paths=[helper,newtest,witness]
run(str(ROOT/'.venv/Scripts/ruff.exe'),'check','--no-cache',*paths);run(str(ROOT/'.venv/Scripts/ruff.exe'),'format','--check','--no-cache',*paths)
run(str(ROOT/'.venv/Scripts/python.exe'),'-I','-B','-m','mypy','--strict','--cache-dir',str(E/'parent-scoped-mypy'),helper,newtest)
h=WT/'docs/HANDOFF.md';raw=h.read_bytes();t=raw.decode('utf-8');oldrow=next(x for x in t.splitlines() if x.startswith('| P6 IR26 actual Root cancellation witness |'));row='| P6 IR26 actual Root cancellation witness | ROOT01a187fc / win-naji; same author remedy ADOPTED | Actual v4 paired ConnectionReset RED5ee/2183/ZIP603ac/raw9441 preserved. Root helpercd242 (50changedlines)+newunitb6da (16cases) ADOPTED READY7508; read-only seal and max2 exact accepted-control reads before terminal, closesrights/refusesinvalidinput/no client orRootpostfence/budget changes. Witness companion4ce2 only ONE real helperSHA literal from dbf/allfunctionguardAST exact underclaim2b825, READY346a. Parent scopedRuff3/format3/strictmypy2 GREEN, fulltools still oldreadonly helpertest5 typeerrors debt. NEXT new16 x86/ARM then actual pairedRoot on separate PUREsnapshot/same review. LateC-after-readseal EPIPE remains unchangedclientUNKNOWN; no everyrace/Rootpositive/phase claim. |';t=t.replace(oldrow,row);assert h.read_bytes()==raw;h.write_bytes(t.encode('utf-8'))
run('git','add',*paths,'docs/HANDOFF.md');run('git','diff','--cached','--check');run('git','commit','-m','fix(p6): validate sealed queued control before Root terminal receipts');head=git('rev-parse','HEAD');run('git','push','origin','HEAD:claude/p6-attestd-runkinds')
(E/'parent-adoption.json').write_text(json.dumps({'head':head,'source_SHA256':sha(WT/helper),'new_test_SHA256':sha(WT/newtest),'one_literal_companion_SHA256':sha(WT/witness),'all_othercriticalpins_held':True,'scope_static':'Ruff3 format3 strictmypy2 GREEN; oldreadonly helpertest5 typeerrors fulltools debt unchanged','native_run':False,'late_cancel_unknown_still_open':True,'phase_closed':False},indent=2)+'\n',encoding='utf-8');print(json.dumps({'head':head,'newcases':16,'native_run':False}))
