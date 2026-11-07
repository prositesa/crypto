from pathlib import Path
import ast
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-native-paper-clock'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-clock-bundle-v1'
BASE='611d334275eaeeee7e8d7d7e63ad7e33e8564a5e'
packet=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-owner-v2/CLOCK_SUPPLIER_INPUTS.json'
assert hashlib.sha256(packet.read_bytes()).hexdigest()=='2ba2d03c911535996fe9be3d318d50a5d2c6171afdccf33d61f9e2497ea94a14'
inputs=json.loads(packet.read_text(encoding='utf-8'))
for p,d in inputs['pins'].items():
    assert hashlib.sha256((W/p).read_bytes()).hexdigest()==d,p
paths=['src/trader/sys/service/paper_clock.py','tests/unit/service/test_paper_clock.py']
assert subprocess.check_output(['git','status','--porcelain','--untracked-files=all'],cwd=W,text=True).splitlines()==['?? '+p for p in paths]
prod=ast.parse((W/paths[0]).read_text(encoding='utf-8'))
retained=next(n for n in prod.body if isinstance(n,ast.ClassDef) and n.name=='_RetainedClockService')
assert [n.name for n in retained.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))]==['_open_session']
assert all(not isinstance(n,ast.Name) or n.id not in {'ThreadPoolExecutor','ProcessPoolExecutor','ClockOffsetEstimator','MemoryRiskRepository'} for n in ast.walk(prod))
tests=ast.parse((W/paths[1]).read_text(encoding='utf-8'))
selectors=[]
for n in tests.body:
    if isinstance(n,ast.FunctionDef) and n.name.startswith('test_'):
        selectors.append(paths[1]+'::'+n.name)
        assert not n.decorator_list
assert len(selectors)==8
import_check=json.loads((Q/'TASK_SOURCE_IMPORT_CHECK.json').read_text(encoding='utf-8'))
assert import_check['exit']==0 and 'Contracts: 32 kept, 0 broken.' in import_check['stdout']
proof={'status':'SOURCE_WIP_REVIEW_OPEN_NATIVE8_UNRUN','base':BASE,'owner_packet_sha256':hashlib.sha256(packet.read_bytes()).hexdigest(),'inputs_exact':inputs['pins'],'files':{p:hashlib.sha256((W/p).read_bytes()).hexdigest() for p in paths},'selectors':selectors,'literal_cases':8,'checks':{'ruff_check':'GREEN both files','ruff_format':'GREEN both files','strict_mypy':'GREEN no issues found in 2 source files','imports':'GREEN32 with explicit actual task PYTHONPATH; source781/dependencies7732'},'original_algorithm_relation':'Private raw service inherits original _BinanceClockService unchanged and overrides ONLY original session opener for actual resource witness; original reader/prober/parser/provider/client/window/meter reused, no estimator/history/new pool.','custody':'Same actually observed startup repo/backend/PaperRepository/Writer/Clock; exact original native parts/provider/cell/client/handler bound once. Stable guarded exported service/reader. Actual operation Tasks registered/shielded, original sessions retained until actual aclose return; short noIO loan metadata lock serializes admission/withdrawal, truthful drain and failure retention.','controls':'Real owner and real Clock/public HTTP DATA; fresh original probe+unchanged finance, pre-start/foreign owner/once-binding/refusal, native public-method substitution, cancelled actual send/late invalidation, held original session close, failed original close retaining debt and explicit fixture recovery.','native':'UNRUN, no Docker/native during quiet TRAIN6F. Actual parent60/S9/config/fees/expiry/prepared/default/source/ARM/full gates/merge/phase OPEN.','preserved_preparation_findings':['Claim prefix StopIteration before source/HF writes preserved in CLAIM_PREPARATION_REFUSAL; resumed verified clean source with actual row.','Cache-only prototype first Ruff namespace/typing imports; intended target filename and imports corrected, candidate never runtime acceptance.','Initial tracked Ruff catch/try style corrected, original withdrawal failures still retained without losing cancellation.','Initial mypy mutable-property literal narrowing across await corrected by live-state accessors; provider bound-source annotation made explicit.','Direct shared-venv import CLI observed canonical main package and failed missing task-only venues; actual task inventory plus explicit task PYTHONPATH proved32. Original failure and origin preserved, no native/readiness followed it.','Nested inline origin probe quoting failed before execution; corrected parsed helper per lesson23.']}
(Q/'SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
rule='  (36) A shared development venv can still import the canonical checkout when a tool runs in a task worktree. Qualify the actual module/source origin and set the tool process task source explicitly for import-graph checks; the working directory alone proves nothing. Preserve the failed/foreign-source result and never call it a product pass or replay native work to diagnose it.\n'
for tree in [W,R]:
    ap=tree/'AGENTS.md';aold=ap.read_bytes();a=aold.decode('utf-8')
    assert '(36)' not in a
    anchor='- Live coordination between assistants';assert a.count(anchor)==1
    a=a.replace(anchor,rule+anchor)
    p=tree/'docs/HANDOFF.md';old=p.read_bytes();lines=old.decode('utf-8').splitlines()
    state='SOURCE WIP on exact UID611d dependency, new ONLY paper_clock.py +WHOLE new8 controls. Actual same observed startup result/backend/Writer/Clock/native parts bound once, original inherited clock algorithms, stable guarded service/reader. Actual shielded operation Task/session-close witnesses retained; short noIO metadata loan lock, close invalidates original root and quiesce precedes borrowed runtime/Store/transport disposal, failed original session close never becomes retirement. Ruff/check/format/strictmypy2 GREEN, actual task import32GREEN after preserved shared-venv wrong-origin refusal; SOURCE_PROOF.json/SHARED_VENV_ORIGIN/TASK_SOURCE_IMPORT_CHECK canonical. NEW8 UNRUN, parent60/source-reviewOPEN2 remains, native/Docker quietF0. Root nonauthor review requested from UID, no development integration/native/factory/S9/phase acceptance yet. Next peer full source review then ordinary current union and genuine new controls, not a disconnected final delivery.'
    for prefix in ['- **ROOT native PAPER clock supplier CURRENT:','| Native PAPER public clock supplier |']:
        found=[i for i,x in enumerate(lines) if x.startswith(prefix)];assert len(found)==1
        lines[found[0]]=('- **ROOT native PAPER clock supplier CURRENT:** '+state) if prefix.startswith('-') else '| Native PAPER public clock supplier | Root01a187fc / UID consumer+reviewer / win-naji | '+state+' |'
    if tree==R:
        idx=next(i for i,x in enumerate(lines) if x.startswith('## Now'))
        lines.insert(idx+2,'ANSWER 2026-11-07 16:25 UTC TO CLAUDE/UID: Root native PAPER clock source/new8 resource controls now actual on claimed branch from611d; statics2GREEN and explicit actual-task import32GREEN, old wrong-venv origin failure preserved and rule36 added. Original algorithms inherited, original native observed owner/client/provider/handler and truthful actual Task/session retirement; no LIVE alias/new pool/history or native/factory acceptance. UID nonauthor integrated source review requested on frozen checkpoint, native8 stillUNRUN quietF0. Expiry ABI accepted only with actual owner-issued once-sampled opaque clock cut, no caller timestamp; original math/FULL/physical registry stays. NewSource does not close S9/config/fees/full5/6.')
        idx=next(i for i,x in enumerate(lines) if x.startswith('## ملخص للمستخدم'))
        lines.insert(idx+2,'- ساعة PAPER الفعلية مكتوبة مع٨ ضوابط مالك وإلغاء وإغلاق؛ التنسيق والأنواع وقواعد الاستيراد ناجحة على مصدر الفرع نفسه. مراجعة المصدر والاختبارات الفعلية باقية، والتهيئة الكاملة لم تكتمل.')
    assert p.read_bytes()==old and ap.read_bytes()==aold
    p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n');ap.write_text(a,encoding='utf-8',newline='\n')
    stage=[*paths,'AGENTS.md','docs/HANDOFF.md'] if tree==W else ['AGENTS.md','docs/HANDOFF.md']
    for args in [['git','diff','--check'],['git','add','--',*stage],['git','commit','-m','feat: compose native PAPER clock with retained physical probes'],['git','push','origin','codex/p5-native-paper-clock' if tree==W else 'main']]:
        subprocess.run(args,cwd=tree,check=True)
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=tree,text=True).strip()
    if tree==W:
        (Q/'SOURCE_COMMIT.json').write_text(json.dumps({'source_head':head,'files':proof['files'],'selectors':selectors,'native':'UNRUN'},indent=2)+'\n',encoding='utf-8')
    print(str(tree),head)
