from pathlib import Path
import ast
import hashlib
import json
import runpy
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
BASE=ROOT/'.cache/p6-full-closure/p5-native-order-machine-20261106/functional-wait-rule-20261106'
Q=BASE/'peer-intent-data-v1'
ready_path=Q/'SOURCE_READY.json'
sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha(ready_path.read_bytes())=='cff8b3573c128c86484426f1c78ffbee7a4e63c72ab35b2c31fb7cb5efed59f8'
ready=json.loads(ready_path.read_text(encoding='utf-8'))
old='33440ede9025ba202fe2daf1275fb0afc4fcbfa1'
new='5ae2eed5908f0fdf0c96d7694f31047813f2266f'
test='tests/unit/adapters/test_gate_face_send_window.py'
def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT)
old_bytes,new_bytes=(git('show',x+':'+test) for x in (old,new))
ot,nt=(ast.parse(x.decode('utf-8')) for x in (old_bytes,new_bytes))
dump=lambda x:ast.dump(x,include_attributes=False)
assert [dump(x) for x in ast.walk(ot) if isinstance(x,ast.Assert)]==[dump(x) for x in ast.walk(nt) if isinstance(x,ast.Assert)]
literal='document["intent_id"] = make_key(1).intent_id'
expected=old_bytes.decode('utf-8')
assert expected.count(literal)==2
expected=expected.replace(literal,'document["leg"] = intent.leg + 1')
line='    from tests.unit.execution.test_journal_model import make_key  # noqa: PLC0415\n'
assert expected.count(line)==1
expected=expected.replace(line,'')
assert dump(ast.parse(expected))==dump(nt)
assert not git('diff','--name-only',old,new,'--','src','deploy').strip()
v7=BASE/'peer-loop-composition-v1/native-peer-driver-v7-composition'
v8=Path(ready['driver']).parent
outer=(v7/'run_peer_checked.py').read_bytes()
for a,b in ready['outer_only_rebinds'].items():
    assert a.encode() in outer
    outer=outer.replace(a.encode(),b.encode())
assert outer==(v8/'run_peer_checked.py').read_bytes()
assert sha(outer)==ready['driver_sha256']
inner=(v7/'peer_inner.py').read_bytes()
assert inner.count(b'6966a6dfa6fe4da4fd0050e5e94d4d4962b67a23b817bac9a69cf7950b408648')==1
inner=inner.replace(b'6966a6dfa6fe4da4fd0050e5e94d4d4962b67a23b817bac9a69cf7950b408648',sha(new_bytes).encode())
assert inner==(v8/'peer_inner.py').read_bytes() and sha(inner)==ready['inner_sha256']
review={
    'status':'CLOSED_NO_BLOCKING_DATA_OR_DRIVER_DELTA_FINDINGS',
    'reviewer':'Root01a187fc independent of P6 author','source':new,
    'data_contract':'TradeIntent.intent_id is computed from IntentKey including actual nonnegative leg. Both DATA-only second intents increment original leg instead of injecting forbidden intent_id. Canonical schema, financial/instrument/authority fields remain unchanged.',
    'proof':'Exact whole-module AST inverse after only two DATA assignments and one unused import. All136 assertions exact, product unchanged. Outer8 bindings and inner one TEST_PIN exact inverse bytes, no runtime rewrite.',
    'driver':str(v8/'run_peer_checked.py'),'driver_sha256':ready['driver_sha256'],'inner_sha256':ready['inner_sha256'],
    'prior_actual_RED':'e7918a03 at terminal_late parse, source/image/cleanup held; prior ACK returned internally but emitted no per-case or closed group report.',
    'native_release':'CLOSED_REPORT_GAP5: coherent5 report required because prior ACK lacks qualified terminal proof, with repaired DATA affecting failed/unexecuted remaining scope. No invented partial acceptance and no ordinary unchanged GREEN replay. Original raw preserved.',
    'full_gate_or_phase_accepted':False,'merge_ack':False,
}
out=Q/'INDEPENDENT_DATA_DRIVER_REVIEW_ROOT.json'
assert not out.exists()
out.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
helper=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helper')
head=git('rev-parse','HEAD').decode('utf-8').strip()
main=helper['update'](ROOT,head,'docs: retain peer DATA failure and release exact canonical identity remedy',[
    ('- **P5 native E2 persisted order machine CURRENT','- **P5 native E2 persisted order machine CURRENT (Root01a187fc / P6 successor / win-naji; PR134 DRAFT):** Source3344 cleared the genuine synchronous fixture/probe frontier but the next actual run stopped in terminal_late DATA parse, raw e7918a03. Forbidden injected intent_id was a fixture error; the product canonical schema stays unchanged. Original ACK invocation returned internally, but no per-case or closed group report was emitted, so zero terminal-qualified cases are claimed. Full2149 source/archive/image and owned-container cleanup held. Source5ae2eed59 changes only both second-intent DATA inputs to the genuine leg-derived identity and removes one unused import. Root independent whole-module inverse review and v8 eight-binding/inner-pin byte proof are CLOSED with no blockers; all136 assertions, products and budgets remain exact. Fixed driver fbbe6dfd / inner8f71a9af is released on full2149/ZIPb422f3f3 for CLOSED_REPORT_GAP5: repaired remaining scope plus missing terminal proof for the internally returned ACK. Evidence: peer-intent-data-v1/INDEPENDENT_DATA_DRIVER_REVIEW_ROOT.json. Original setupRED4774 and DATARED e791 remain preserved; no schema/budget relaxation or invented partial pass. Default production inputs/Clock/SYSTEMALGO/factory, current gates, verified main merge/deployment and full5/6 remain open.'),
    ('| P5 native E2 persisted order machine |','| P5 native E2 persisted order machine | Root01a187fc / P6 successor / win-naji; PR134 DRAFT | Source5ae2 canonical leg DATA remedy + v8 driver independent review CLOSED0. Prior actual setup/Data RED retained; no qualified group yet. Closed-report-gap5 released on exact freeze; factory/full acceptance open. |'),
],'- ROOT تصحيح بيانات فحص الأوامر اجتاز المراجعة، والنتائج السابقة محفوظة دون تغيير مخطط المنتج أو المهل. كيمي مخصّص للمرحلة٨ ويجري التحقق من وصول التكليف؛ شغل٥ و٦ مستمر.',cleanup_root_summaries=True)
(Q/'ROOT_DATA_REVIEW_RECORD.json').write_text(json.dumps({'main':main,'review_sha256':sha(out.read_bytes())},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'main':main,'review':review['status']}))
