from pathlib import Path
import json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p6-attestd-runkinds'; Q=Path(__file__).parent
def run(a): return subprocess.check_output(a,cwd=W,text=True,encoding='utf-8').strip()
p=W/'tests/unit/deploy/test_brain_version_startup.py'; t=p.read_text(encoding='utf-8')
old='''    with pytest.raises(helper.HeldError, match="genuine STATUS operation context unavailable"):
        owner.resolve(startup._canonical(json.loads(_version(kind="STATUS", model="sonnet"))))'''
new='''    # STATUS has its own closed model-free grammar and still needs a v2 owner.
    with pytest.raises(helper.HelperError, match="missing or unknown policy field"):
        owner.resolve(_version(kind="STATUS", model="sonnet"))
    with pytest.raises(helper.HeldError, match="version2"):
        owner.resolve(_version(kind="STATUS", timeout_ms=5000))'''
assert t.count(old)==1; p.write_text(t.replace(old,new,1),encoding='utf-8',newline='\n')
p=W/'tests/unit/deploy/test_brain_root_policy.py'; t=p.read_text(encoding='utf-8')
old='    assert launch.account == ()\n    assert launch.home == Path("/home/ai/claude/accounts")'
new='    assert launch.account == ()\n    assert type(launch.account_context) is homes.AccountContext\n    assert launch.home_custody is None  # Pure decoded DATA is not native HOME custody.\n    assert launch.home == Path("/home/ai/claude/accounts")'
assert t.count(old)==1; p.write_text(t.replace(old,new,1),encoding='utf-8',newline='\n')
paths=['tests/unit/deploy/test_brain_root_policy.py','tests/unit/deploy/test_brain_version_startup.py']
result=[]
for argv in [[str(R/'.venv/Scripts/ruff.exe'),'format',*paths],[str(R/'.venv/Scripts/ruff.exe'),'check',*paths],[str(R/'.venv/Scripts/mypy.exe'),'--strict',*paths]]:
 p=subprocess.run(argv,cwd=W,text=True,encoding='utf-8',capture_output=True); result.append({'argv':argv,'exit':p.returncode,'output':p.stdout+p.stderr})
 (Q/'STATIC_V2.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8'); print(p.stdout,p.stderr)
 if p.returncode: raise SystemExit(p.returncode)
p=W/'AGENTS.md'; prior=p.read_bytes(); t=prior.decode('utf-8')
lesson='- Fixture API evolution (Root, 2026-11-07): when a retained functional or unit rig wraps a changed production callback, preserve its exact keyword-only parameters and original forwarding. Qualify positive table/render controls against the current closed account/context grammar and retain separate unbound refusals; decoded DATA never proves native HOME custody or helper authority. Source-pin tests follow the exact reviewed dependency bytes, and their native self-test acceptance is requalified separately. Preparation uses exact source literals and existing project tools before dispatch.\n\n'
anchor='## 5. Before you stop'; assert t.count(anchor)==1 and 'Fixture API evolution (Root' not in t
assert p.read_bytes()==prior; p.write_text(t.replace(anchor,lesson+anchor,1),encoding='utf-8',newline='\n')
p=W/'docs/HANDOFF.md'; prior=p.read_bytes(); t=prior.decode('utf-8')
body='SOURCE REVIEW/STATIC ONLY: ordinary exact child150662da30e8 adopted into SAMEPR48; child original causalRED14 and A/B actualRED12+2975PASS each preserved. Parent actual failed12 fixtures now use original v2 closed context codec in explicitly DATA-only table/render rig, retain real unbound refusal/nativeHOME absence, original callback custody keyword/forwarding, exact STATUS model-free grammar, current doc citation and source hash pins. No parent product semantics changed beyond reviewed child3productionfiles. Ruff/format/strictmypy8 PASS; final changed2 PASS. Original preparation literal/parse/tool failures preserved BEFORE native. Failed12 native UNRUN; child2975 not replayed; standalone native pin witnesses still need qualification. CLAIM SUPPLEMENT BEFORE NEXT SOURCE: forwardport ONLY already-reviewed PR148 six-hour constant/broker/literal delta to scripts/linux_gate.py,scripts/linux_uid_peer_fixture.py,tests/unit/scaffold/test_linux_gate.py, keeping all other ASTs/role/test judges exact; do not import fulltrain ancestry. This user6h dependency precedes future native dispatch. Residual inverse collision/check-probe/Coreexpiry, actualARM/fullgate/integratedreview/verifiedMAIN/release/phase5/6 OPEN.'
lines=t.splitlines()
for i,line in enumerate(lines):
 if line.startswith('- **ROOT child150 parent integration CURRENT:'): lines[i]='- **ROOT child150 parent integration CURRENT:** '+body
 if line.startswith('| PR48 child150 parent integration |'): lines[i]='| PR48 child150 parent integration | Root01a187fc / win-naji | '+body+' |'
t='\n'.join(lines)+'\n'
anchor='## ملخص للمستخدم (Arabic summary for the user)\n\n'; assert t.count(anchor)==1
t=t.replace(anchor,anchor+'- استُلم إصلاح عزل انشغال المزوّد وجرى ربط مصدره ومراجعة١٢ حالة قديمة؛ فحوص المصدر الثابتة خضراء، والفحص الفعلي لهذه الحالات لم يبدأ بعد.\n',1)
assert p.read_bytes()==prior; p.write_text(t,encoding='utf-8',newline='\n')
for a in [['git','diff','--check'],['git','add','--','AGENTS.md','docs/HANDOFF.md','tests/architecture/test_status_current_scope.py','tests/unit/deploy/test_brain_root_policy.py','tests/unit/deploy/test_brain_spawn_helper.py','tests/unit/deploy/test_brain_version_startup.py','tests/unit/deploy/test_wrappers_static.py','tests/unit/deploy/test_image_context.py','tests/unit/deploy/test_brain_clock_daemon_relay.py','tests/unit/deploy/test_brain_status_cancel_native.py'],['git','commit','-m','Merge reviewed provider busy isolation and qualify retained parent fixtures'],['git','push','origin','claude/p6-attestd-runkinds']]: subprocess.run(a,cwd=W,check=True)
head=run(['git','rev-parse','HEAD']); assert run(['git','ls-remote','origin','refs/heads/claude/p6-attestd-runkinds']).split()[0]==head
(Q/'PARENT_SOURCE_DELIVERY.json').write_text(json.dumps({'head':head,'status':'STATIC_GREEN_NATIVE_UNRUN','child':'662da30e8fbb087c43c66397a34541409201cf23','claim_supplement':body},indent=2)+'\n',encoding='utf-8')
print(head)
