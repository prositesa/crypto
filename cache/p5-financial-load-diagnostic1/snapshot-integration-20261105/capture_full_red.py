"""Read-only original evidence capture and AST/source hash qualification."""
from pathlib import Path
import ast
import hashlib
import json
import shutil
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
archive=root/'.cache/continuation-20261024/linux-archives/P5-SNAPSHOT-CURRENT-13c33'
run=archive/'source/.cache/linux-gate/P5-SNAPSHOT-CURRENT-FULL-13C33/run-0001'
out=Path(__file__).parent/'current-full-RED-13c33'
out.mkdir(exist_ok=True)
pins={}
for p in [*run.iterdir(),archive/'manifest.json',archive/'gate-P5-SNAPSHOT-CURRENT-FULL-13C33-result.json',archive/'gate-P5-SNAPSHOT-CURRENT-FULL-13C33-process.json',archive/'gate-P5-SNAPSHOT-CURRENT-FULL-13C33.log']:
    if p.is_file():
        dest=out/'originals'/p.name;dest.parent.mkdir(exist_ok=True)
        shutil.copyfile(p,dest)
        pins[p.name]=hashlib.sha256(dest.read_bytes()).hexdigest()
assert pins['gate-P5-SNAPSHOT-CURRENT-FULL-13C33.log']=='06d8eb0d32fe41877250f3c30afd3e87601451f2f0d25671b7a19c3c7bcfb36f'
manifest=json.loads((archive/'manifest.json').read_text(encoding='utf-8'))
bad=[]
for rel,expected in manifest['files'].items():
    p=archive/'source'/rel
    if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=expected:bad.append(rel)
assert not bad,bad
failures=json.loads((run/'failures.json').read_text(encoding='utf-8'))['failures']
selectors=[]
for fail in failures:
    rel,name=fail['id'].split('::');func=name.split('[')[0]
    tree=ast.parse((archive/'source'/rel).read_text(encoding='utf-8'))
    assert any(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==func for n in tree.body)
    for n in ast.walk(tree):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize':
            arg=n.args[0]
            if isinstance(arg,ast.Constant): names=arg.value.split(',')
            else:names=[e.value for e in arg.elts]
            assert 'request' not in [s.strip() for s in names]
    selectors.append({'leg':fail['leg'],'selector':fail['id'],'native_scheduling':'Root only; failures already collected, no uncollected scope','reserved_names':'PASS'})
summary=json.loads((run/'summary.json').read_text(encoding='utf-8'))
steps=json.loads((run/'observed-results.json').read_text(encoding='utf-8'))
report={'status':'WHOLE_GATE_RED_PRESERVED_ROOTCAUSE_UNRESOLVED','head':manifest['head'],'source_identity':{'manifest_files':len(manifest['files']),'all_present_hash_exact':True,'source_zip_sha256':hashlib.sha256((archive/'source.zip').read_bytes()).hexdigest(),'original_gate_source_unchanged':True,'summary_head_unknown':'Archive manifest/result provide actual13c source identity; do not invent summary head.'},'original_evidence_pins':pins,'counts':summary['counts'],'observed_results':steps,'selectors':selectors,'findings':[
{'id':'OMS-A','phase':'Contextmanager setup before test body','chain':'native_sent_rig enter -> real native TX1 commit succeeds -> journal.mark_sent(record.key) -> DbJournal._io -> SinkFailureError DB_WRITE_FAILED from None','proven':'Original normalization catches SQLite/Store/Migration/WriterClosed/OSError/TimeoutError. Inner class/cause not retained in displayed trace; cannot assert timeout even though B is a proved timeout.','candidates':'Actual writer wait deadline or actual SQLite/Store/OS failure. Need passive inner exception and writer queue operation completion timing on SAME immutable input/budget.'},
{'id':'OMS-B','phase':'Contextmanager setup before restart/assertion body','chain':'native_fill_rig -> native TX1/mark_sent succeeds -> OMS.acknowledge -> WriterThread.call -> concurrent Future.result(timeout=0.5) -> TimeoutError','proven':'Existing500ms caller wait expired before Future finished. Trace does not prove queued vs running vs late committed, nor reason for time spent. No timeout raise authorized.','candidates':'Queue admission delay, worker execution/audit/SQLite/fsync path delay; need passive operation-start/end/exception/late-completion observations without changing wait or financial operation.'},
{'id':'SI5C-B','phase':'Within body flood running, peer1002 contextmanager ENTER; before halt/venue proof assertions','chain':'peer(1002) -> Sender.ready -> received control JSON does not equal required pid+readyTrue shape','proven':'Control socket receive succeeded JSON mapping, readiness predicate failed. Raw value not retained. Could be broker error map or reaped sender pid+exit before readiness. UID mismatch, admission, send/connect failure are not identified by current trace.','candidates':'Broker pre-fork validate/credentials/capacity error, sender pre-ready failure incl connect/send/native setup. Root SI5c owner should preserve exact child exit/error shape and bounded safe stage diagnostics; no readiness fabrication.'}],
'causality':'Snapshot goal changes risk/cash.py, durable_state.py, replay_scope.py and its tests; integrated base contains pure/UID prerequisites. Successful full-gate counts do not exonerate any input. Existing logs alone establish no regression cause in Snapshot, UID patch, concurrency or environment. Actual old source writer does not include new Admin reader C/D. Do not transfer D evidence here.',
'next':'Root controls exact failed-only selectors, source identity and safe native runner. Prefer a passive, non-secret inner diagnostic on SAME13c source before any repair claim: capture exception class/sqlite code/native wait timing and operation completion status; preserve original500 budgets/operations/expectations, never retry financial work or mutate result. All diagnostics require precise owner claim. SI5c delegated to active Claude owner. Whole gate stays RED; no full47k repeat now and no provisionalGREEN.'}
(out/'TRIAGE.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps({'path':str(out),'sha256':hashlib.sha256((out/'TRIAGE.json').read_bytes()).hexdigest(),'manifest_files':len(manifest['files']),'raw_evidence_files':len(pins)}))
