from pathlib import Path
import ast
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-reported-positions'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-reported-position-pending-v1/corrected-utc-remedy-v1'
BASE = '60d72841cd4274abc069aa0c037b13d87c9d4f2c'
source = 'src/trader/store/repos/recon_positions.py'
tests = 'tests/unit/store/test_native_recon_positions.py'
def old(path):
    return subprocess.check_output(['git','show',BASE+':'+path],cwd=R).decode('utf-8')
def nodes(text):
    t=ast.parse(text)
    return {n.name:n for n in ast.walk(t) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
before,after=nodes(old(source)),nodes((W/source).read_text(encoding='utf-8'))
assert before.keys()==after.keys()
found=0
for n in ast.walk(before['pending']):
    if isinstance(n,ast.BoolOp):
        removed=[v for v in n.values if ast.unparse(v)=='ts_utc_ns > now(self._clock)']
        if removed:
            assert len(removed)==1
            n.values=[v for v in n.values if v is not removed[0]]
            found+=1
assert found==1
assert all(ast.dump(n)==ast.dump(after[k]) for k,n in before.items())
bt,at=nodes(old(tests)),nodes((W/tests).read_text(encoding='utf-8'))
assert all(ast.dump(n)==ast.dump(at[k]) for k,n in bt.items())
new=sorted(set(at)-set(bt))
assert new==['test_captured_corrected_utc_is_not_compared_with_raw_store_clock','test_corrected_cut_data_keeps_original_strict_sql_count_bounds']
cases=0
for name,n in at.items():
    if not name.startswith('test_'):
        continue
    count=1
    for d in n.decorator_list:
        if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
            assert 'request' not in ast.literal_eval(d.args[0]).split(',')
            assert isinstance(d.args[1],(ast.List,ast.Tuple))
            count*=len(d.args[1].elts)
    cases+=count
assert cases==27
assert not Q.exists()
Q.mkdir()
proof={'finding':'RECON-POSITION-UTC-EPOCH-01','status':'SOURCE_REMEDY_REVIEW_PENDING_NATIVE_UNRUN','prior_source':BASE,'actual_source_caller':'369ec7dc97b71da53ff8bf9d050c96639fc81824: Source captured.clock_cut.utc_ns is native corrected UTC, not raw Store Clock.now UTC','fault':'Old helper compared corrected cut >raw host now and refused valid positive exchange offset; discovered by original consumed source review before any native run','remedy':'Remove ONLY cross-epoch future comparison; strict int0..2^63-1, original Writer/Store/Clock/FULL/CAS/all-input validation and every other product function body exact. Native Source must authenticate actual original corrected cut; scalar is never authority. Audit timestamp keeps original Store Clock algorithm.','old_test_functions_exact':len([x for x in bt if x.startswith('test_')]),'new_functions':new,'total_literal_cases':cases,'statics':'Ruff check/format and strict mypy both files GREEN','native':'ALL27 UNRUN/quiet TRAIN6F; no native RED fabricated','files':{p:hashlib.sha256((W/p).read_bytes()).hexdigest() for p in [source,tests]},'review':'Requested E11 nonauthor delta/caller review, old0950 row-mechanics proof retained historical for original source'}
(Q/'SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
rule='  (35) A native corrected UTC cut is not comparable with a raw host UTC reading as an authority check. Preserve the exact captured cut and its strict storage bounds in row primitives; the actual Source authenticates its original Clock/controller/epoch and deadline. Never reject a valid positive exchange offset or replace source proof with a raw-host future-time fence.\n'
for tree in [W,R]:
    p=tree/'docs/HANDOFF.md'
    old_bytes=p.read_bytes()
    lines=old_bytes.decode('utf-8').splitlines()
    state=('SOURCE UTC remedy from60d/old8e80: actual Source369ec consumes native CORRECTED cut; original raw-host future check was wrong across epochs (OPEN1 discovered before native). ONLY that comparison removed, strict SQL timestamp/count and every other original owner/FULL/CAS/function body unchanged. Added5 meaningful offset/invalid-count controls, original22 preserved, total27UNRUN; statics2GREEN. E11 nonauthor review pending; old0950 row-mechanics proof retained historical, not actual corrected-cut acceptance. Evidence native-reported-position-pending-v1/corrected-utc-remedy-v1/SOURCE_PROOF.json. P6 actual same-FULL position wire369ec +clock split9168 +ALGO sidecarbe66 source delivered, all native/full integration OPEN. No Docker/native until Claude explicit TRAIN6F release; next E11 review, ordinary corrected supplier union, actual current Source controls.')
    for prefix in ['- **ROOT reported-position pending supplier CURRENT:', '| Native reported-position SQL pending supplier |']:
        indexes=[i for i,x in enumerate(lines) if x.startswith(prefix)]
        assert len(indexes)==1,(tree,prefix)
        i=indexes[0]
        lines[i]=('- **ROOT reported-position pending supplier CURRENT:** '+state) if prefix.startswith('-') else ('| Native reported-position SQL pending supplier | Root01a187fc / E11 reviewer / P6 Source consumer / win-naji | '+state+' |')
    for i,x in enumerate(lines):
        if x.startswith('- مراجعة مصدر كتابة المراكز مغلقة'):
            lines[i]='- ربط المراكز كشف مقارنة خاطئة بين توقيت المنصة المصحح وتوقيت الجهاز؛ صُلّحت قبل أي تشغيل، ومراجعة التصحيح باقية. الأصل٢٢ اختبارًا محفوظة وأضيفت٥؛ كل٢٧ غير مشغلة.'
    if tree==R:
        for i,x in enumerate(lines):
            if x.startswith('- **ROOT priority merge queue CURRENT'):
                lines[i]=x.replace('precheck/full authoritative gate/source receipt PENDING','precheckGREEN; actual full authoritative gate/source receipt RUNNING')
            elif x.startswith('- **ROOT shared error lessons CURRENT:'):
                lines[i]=x.replace('through34','through35').replace('Latest32','Latest35 native-corrected-vs-raw-host UTC qualification;32')
        idx=next(i for i,x in enumerate(lines) if x.startswith('## Now'))
        lines.insert(idx+2,'ANSWER 2026-11-07 14:41 UTC TO CLAUDE: CurrentF0e precheckGREEN/source-clean and full-gateSTART received, RootDocker/native0 remains until your release. Reported-position integration review found cross-epoch raw-host future fence; corrected before any native, preserved original failure finding and22 controls, new5/27totalUNRUN, E11 review pending. P6 current source clock9168/position369ec/ALGO sidecarbe66 continues full consumer. E11 precontext sourcec0fa six-file28+1 controls frozen/nativeUNRUN, Root integrated review next. UID genuine runtime metadata/startup-observation seam +PAPER clock loan ABI agreed, frozen owner packet pending. All per-head ACK still false; no phase completion claim.')
    ap=tree/'AGENTS.md'
    aold=ap.read_bytes()
    a=aold.decode('utf-8')
    assert '(35)' not in a
    anchor='- Live coordination between assistants'
    assert a.count(anchor)==1
    a=a.replace(anchor,rule+anchor)
    assert p.read_bytes()==old_bytes and ap.read_bytes()==aold
    p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
    ap.write_text(a,encoding='utf-8',newline='\n')
    paths=[source,tests,'AGENTS.md','docs/HANDOFF.md'] if tree==W else ['AGENTS.md','docs/HANDOFF.md']
    for args in [['git','diff','--check'],['git','add','--',*paths],['git','commit','-m','fix: preserve native corrected position UTC without host epoch comparison'],['git','push','origin','codex/p5-native-reported-positions' if tree==W else 'main']]:
        subprocess.run(args,cwd=tree,check=True)
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=tree,text=True).strip()
    if tree==W:
        (Q/'SOURCE_COMMIT.json').write_text(json.dumps({'source_head':head,'files':proof['files'],'literal_cases':cases},indent=2)+'\n',encoding='utf-8')
    print(str(tree),head)
