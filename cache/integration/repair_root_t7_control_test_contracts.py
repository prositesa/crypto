from pathlib import Path
import ast
import datetime
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-private-vault-migration-source'
Q = R / '.cache/p6-full-closure/train7-pr142-inherited-repair-v1/root-image-fixtures'
def git(*args):
    return subprocess.check_output(['git', *args], cwd=W).decode('utf-8').strip()
base = git('rev-parse', 'HEAD')
assert base.startswith('8ffcf4ffb') and not git('status', '--porcelain')
files = ['tests/unit/service/test_safety_admin_binding.py', 'tests/unit/control/test_authority.py']
old = {f: (W / f).read_text(encoding='utf-8') for f in files}
suppliers = ['src/trader/sys/service/admin_reads.py', 'src/trader/sys/control/authority.py', 'tests/unit/control/support.py']
supplier_data = {f: subprocess.check_output(['git', 'show', f'{base}:{f}'], cwd=W) for f in suppliers}
authority = supplier_data[suppliers[1]].decode('utf-8')
assert authority.index('prefix = self._prefix_fallback.prefix_snapshot()', authority.index('    def go_live')) < authority.index('if consent.consent_id in self._voided_consents', authority.index('    def go_live'))
assert 'stop_live_this_process=stop' in supplier_data[suppliers[0]].decode('utf-8')
assert 'emergency_this_process=emergency' in supplier_data[suppliers[0]].decode('utf-8')
support = supplier_data[suppliers[2]].decode('utf-8')
assert 'def prefix_snapshot(self)' in support and 'rows = self.control_rows()' in support
cause = {'base': base, 'grade': 'ACTUAL_ORIGINAL_NATIVE_FAILURE_PLUS_EXACT_COMMITTED_SOURCE_AST', 'native_receipt': '.cache/integration/receipts/t7diag-hcc4451e7e.json', 'failures': ['test_actual_deferred_owner_live_read_and_endpoint_close_preserves_borrowed_store', 'test_an_unreadable_history_refuses_the_restore[fallback]'], 'cause': ['Read projection intentionally names only this-process flags; old fixture expected process-agnostic names.', 'Unreadable actual DATA fallback raises during mandatory prefix_snapshot before durable history check; specific refusal is CONTROL_PREFIX_UNAVAILABLE. Unreadable audit still reaches CONSENT_VOIDED.'], 'suppliers': {f: hashlib.sha256(b).hexdigest() for f,b in supplier_data.items()}, 'runtime': 'No native dispatch, actual permission or phase claim.'}
(Q / 'CONTROL_TEST_CONTRACT_MEASURED_CAUSE.json').write_text(json.dumps(cause, indent=2) + '\n', encoding='utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
def handoff(answer, row=None):
    p=W/'docs/HANDOFF.md'; prior=p.read_bytes(); text=prior.decode('utf-8'); marker='## Now (current entries only)\n\n'; assert text.count(marker)==1
    text=text.replace(marker, marker+f'ANSWER {stamp} TO CLAUDE/ROOT: '+answer+'\n',1)
    if row:
        lines=text.splitlines(); at=next(i for i,x in enumerate(lines) if x.startswith('| TRAIN7 reaper scheduling fixture repair |')); lines.insert(at+1,row); text='\n'.join(lines)+'\n'
    assert p.read_bytes()==prior; p.write_text(text,encoding='utf-8',newline='\n')
def commit(message, selected):
    for command in [['git','diff','--check'],['git','add','--',*selected],['git','commit','-m',message],['git','push','origin','codex/p6-private-vault-migration-source']]: subprocess.run(command,cwd=W,check=True)
(Q / 'CONTROL_TEST_CONTRACT_PREPARATION_REFUSAL.json').write_text(json.dumps({'grade':'PREPARATION_ASSERTION_BEFORE_ANY_SOURCE_WRITE','claim':'8ffcf4ffb','cause':'Initial expected original test block incorrectly included a live_authorized assertion absent in actual exact source; re-read original block and retain every real assertion. No project test/product bytes had changed.'},indent=2)+'\n',encoding='utf-8')
f=files[0]
a='    assert dict(reply.rows[0]) == {"live_authorized": False, "stop_live": False, "emergency": False}\n'
b='    assert dict(reply.rows[0]) == {\n        "live_authorized": False,\n        "stop_live_this_process": False,\n        "emergency_this_process": False,\n    }\n'
assert old[f].count(a)==1
new={f:old[f].replace(a,b,1)}
assert ast.dump(ast.parse(new[f].replace(b,a,1)),include_attributes=False)==ast.dump(ast.parse(old[f]),include_attributes=False)
f=files[1]
tree=ast.parse(old[f]); node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='test_an_unreadable_history_refuses_the_restore')
segment=ast.get_source_segment(old[f],node); assert segment
a='    restarted = authority(audit, fallback)\n    assert restarted.restore(record, recovery_passed=True, current_consent_id=CONSENT) is False\n    built = package()\n    with pytest.raises(AuthorityRefusedError, match="CONSENT_VOIDED"):\n        restarted.go_live(consent=consent(built), package=built, actor="HUMAN")'
b='    restarted = authority(audit, fallback)\n    before = (list(audit.rows), list(fallback.rows))\n    assert restarted.restore(record, recovery_passed=True, current_consent_id=CONSENT) is False\n    assert restarted.live_authorized is False\n    built = package()\n    refusal = "CONTROL_PREFIX_UNAVAILABLE" if sink == "fallback" else "CONSENT_VOIDED"\n    with pytest.raises(AuthorityRefusedError, match="^" + refusal + "$"):\n        restarted.go_live(consent=consent(built), package=built, actor="HUMAN")\n    assert (restarted.live_authorized, restarted.lva) == (False, None)\n    assert (audit.rows, fallback.rows) == before'
assert segment.count(a)==1 and old[f].count(segment)==1
new[f]=old[f].replace(segment,segment.replace(a,b,1),1)
assert ast.dump(ast.parse(new[f].replace(b,a,1)),include_attributes=False)==ast.dump(ast.parse(old[f]),include_attributes=False)
for f,text in new.items(): (W/f).write_text(text,encoding='utf-8',newline='\n')
env=dict(os.environ);env['MYPYPATH']=str(W/'src'); checks=[]
for name,args in [('ruff',[str(R/'.venv/Scripts/ruff.exe'),'check',*files]),('format',[str(R/'.venv/Scripts/ruff.exe'),'format','--check',*files]),('mypy',[str(R/'.venv/Scripts/mypy.exe'),'--strict',*files])]:
    run=subprocess.run(args,cwd=W,env=env,capture_output=True,encoding='utf-8'); (Q/f'CONTROL_TEST_CONTRACT_{name.upper()}.log').write_text(run.stdout+run.stderr,encoding='utf-8');checks.append({'tool':name,'exit':run.returncode});assert run.returncode==0,(name,run.stdout,run.stderr)
proof={'base':base,'test_sha256':{f:hashlib.sha256((W/f).read_bytes()).hexdigest() for f in files},'inverse':'Whole two modules AST exact after inverse declared projection names and exact fallback/audit refusal plus stronger no-write/no-RAM assertions. All other endpoint/close/original test goals exact.','product':'ALL source bytes unchanged','checks':checks,'native':'Original two failures after UNRUN; current pregate/affected/full pending.'}
(Q/'CONTROL_TEST_CONTRACT_SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
handoff('Root repaired current read projection two exact this-process names +specific unavailable fallback-prefix error; audit refusal remainsCONSENT_VOIDED. Added exact no-write/no-RAM-grant oracles; all other original test bodies inverseAST exact, ALLproduct bytes unchanged. Ruff/format/mypy2GREEN; native2afterUNRUN, no phase acceptance. Evidence root-image-fixtures/CONTROL_TEST_CONTRACT_SOURCE_PROOF.json.', '| TRAIN7 read-only control contract fixtures | Root01a187fc / win-naji / SAME142 | Two measured stale test contracts repaired, no product changes; exact projection this-process names and prefix-before-history specific refusal, stronger no-write/no-RAM assertions. Current Ruff/format/mypy2GREEN; original2after/currentPG/affected/native/full acceptance pending. |')
commit('test: align control read fixtures with current prefix and process contract',[*files,'docs/HANDOFF.md'])
print(json.dumps({'head':git('rev-parse','HEAD'),'checks':checks,'native':'UNRUN'}))
