from pathlib import Path
import ast,json,hashlib
base=Path('.cache/p4-impl/R11/resume-20261019')
raw=base/'market-source-values-windows-a990d15eed5d4e2ab3eb58b144294217/stdout.txt'
files=['src/trader/marketdata/supervisor.py','src/trader/marketdata/snapshots.py','src/trader/marketdata/book_sync.py','tests/unit/marketdata/test_owned_source_values.py','tests/unit/marketdata/hubkit.py']
refs=[]
names={'_replacement_delivers','_hand_over','prepare','begin_generation','on_depth','_tick','_issue','test_actual_standby_book_cannot_repair_failed_current_book','settle','advance'}
for f in files:
    tree=ast.parse(Path(f).read_text(encoding='utf-8'))
    refs.extend({'path':f,'name':n.name,'line':n.lineno,'end':n.end_lineno} for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in names)
report={'status':'READ_ONLY_FIRST_WINDOWS_FIXTURE_ORDER_DIAGNOSIS','stdout_path':str(raw),'stdout_sha256':hashlib.sha256(raw.read_bytes()).hexdigest(),'source_pins':{f:hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in files},'references':refs,'actual_failure':'test_owned_source_values.py577 next(snapshot_request for standby) raises StopIteration; no request was ready.','cause':['Depth ingress may create the standby generation with _admit but live=False.','Actual replacement_delivers waits listed AND canary before hand_over starts actual BookGenerationHook.prepare.','Actual prepare calls begin_generation, which marks it live and sets original quiet deadline.','_tick skips nonlive generation regardless buffered depth. Fixture pushes genuine canary only after the failed poll.'],'bounded_repair_proposal_not_executed':['Move the existing matching actual standby canary before the failing poll.','Settle actual native prepare without time restamping/manual generation/watch fields.','Deliver actual depth once native preparation is live; buffered_events then satisfies the original poll condition, without waiting the five-second quiet fallback.','Poll/apply actual snapshot and keep synchronous standby/no-repair assertions before allowing prepare next deadline/handover.','Advance only the actual prepare polling deadline (snapshots.POLL_NS=250ms) or existing deterministic waiter deadline; no arbitrary host sleep.'],'limits':['This diagnoses fixture ordering, not a source defect or successful repair.','No product/test edits, runtime/imports, reruns or source freeze performed.','Original818PASS/4FAIL report remains unchanged; Linux leg was still parent-owned at diagnosis.']}
out=base/'market-source-standby-fixture-diagnosis.json'
with out.open('x',encoding='utf-8') as stream:json.dump(report,stream,indent=2)
print(hashlib.sha256(out.read_bytes()).hexdigest())
