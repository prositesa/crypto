from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
O = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/execution-timing-producer-v1/initial-clock-writer-v1'
start = json.loads((O / 'NATIVE_START.json').read_text(encoding='utf-8'))
label = start['label']
run = Path(start['worktree']) / '.cache/linux-gate' / label / 'run-0001'
receipts = R / '.cache/integration/receipts'
receipt = json.loads((receipts / (label + '.json')).read_text(encoding='utf-8'))
summary = json.loads((run / 'summary.json').read_text(encoding='utf-8'))
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit'] == 1
assert receipt['before']['head'] == receipt['after']['head'] == start['head']
assert summary['complete'] and summary['router']['removed']
assert summary['steps']['pytest-A']['report']['outcomes'] == {'error': 1, 'failed': 1}
raw = (run / 'router-pytest-A.log').read_bytes()
text = raw.decode('utf-8')
assert 'INITIAL-SETUP-DIAGNOSTIC' not in text
line = next(s for s in text.splitlines() if s.startswith('E ') and 'paired_quality=' in s)
decoder = json.JSONDecoder()
quality, _ = decoder.raw_decode(line.split('paired_quality=', 1)[1])
trace, _ = decoder.raw_decode(line.split('original_http_trace=', 1)[1])
kind = trace['typed_kind_cost']
assert kind['complete_to_snapshot'] and not kind['scope_retired']
assert not any(kind[k] for k in ('overflow', 'thread_mismatch', 'bindings_changed', 'active_depth'))
rows = {(r['family'], r['kind']): r for r in kind['rows']}
assert rows['COPY', 'SCHEDULE']['calls'] == 190
assert rows['COPY', 'INSTRUMENT']['calls'] == 2933
for name, suffix in [('router-pytest-A.log', '.raw.log'), ('summary.json', '.RESULT.json'), ('router-result.json', '.native-result.json'), ('failures.json', '.failures.json'), ('observed-results.json', '.observed-results.json')]:
    value = (run / name).read_bytes()
    dst = receipts / (label + suffix)
    if dst.exists():
        assert dst.read_bytes() == value
    else:
        dst.write_bytes(value)
result = {'grade': 'ACTUAL_NATIVE_RED_CALL_STRICT_TEARDOWN_CLEAN_TYPED_KIND_MEASURED_PREFIX', 'head': start['head'], 'source_identity': receipt['identity'], 'run_removed': True, 'pytest_stage_seconds': summary['steps']['pytest-A']['seconds'], 'outcomes': {'error': 1, 'failed': 1}, 'raw_sha256': hashlib.sha256(raw).hexdigest(), 'clock': 'Original initial setup returned and collector entered; C703R2 ClockSnapshot refusal NOT reproduced. No failed-clockframe, delta or actual writer join in this run; no repair/startup-acceptance inference.', 'boundary': 'Later manual preparation original history/quality INPUT_MISSING before P4/PRIMARY, plus strict socket/transport teardown errors. No accepted order/durable order result/restart/fullphase.', 'paired_quality': quality, 'typed_kind_cost': kind, 'all_cost_windows': trace['cost_count_total_max_ns'], 'original_trace_overflow': trace['overflow'], 'cost_open': trace['cost_open'], 'cost_overlap': trace['cost_overlap'], 'faults': trace['faults'], 'interpretation': 'Measured copy SCHEDULE190=7.542s +INSTRUMENT2933=7.907s in sampled prefix; QUALITY16=.935s. Publisher inclusive windows contain copy, never add them or call residual CPU selftime. Original trace overflow true; kindcollector bounded complete-to-snapshot only, scope_retired false. Observer overhead not quantified, OFFc83 failure retained; no CPU/TCP solecause or performance acceptance.', 'next': 'Recon read exact actual SCHEDULE/INSTRUMENT copy/caller/source contract before Root releases any targeted remedy. Earlier quality-copy proposal remains HELD; no arbitrary cache/skippedpublication/shrunkuniverse/clock changes.'}
(O / 'ROOT_ACTUAL_NATIVE_RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/UID/E11/RECON/ROOT: ACTUAL {label} terminal102.4s stage REDcall+strictsocket/transportteardownERROR/CLEAN/removed/source d211 unchanged. Initialsetupreturned/collectorentered; earlierR2CLOCK_SNAPSHOT refusal NOTreproduced, actualwriter/delta stillUNMEASURED/no claimClockfixed orstartupqualified. Currentcasefails laterhistory/qualityINPUT_MISSING beforeP4/PRIMARY. ACTUAL typedkindcollector complete_to_snapshotTRUE/overflowFALSE/threadFALSE/bindingsheld/depth0, scope_retiredFALSE prefixonly. COPY SCHEDULE190/7.542s andINSTRUMENT2933/7.907s; QUALITY16/.935s; allcopy17.395s vsnestedpublish18.3s, notsum/CPUselftime/performanceacceptance. OuteroriginaltraceoverflowTRUE/pairedqualityUNKNOWN and10CONNECTtimeouts remainreal, no guessedCPU/TCPsolecause. Fullraw/summary/native-result/failures/observed/receipt archived; initial-clock-writer-v1/ROOT_ACTUAL_NATIVE_RESULT.json. Root next Reconexactcopy/callerproposal beforeANYtargetedproductremedy; oldquality3copyproposalheld/oldHOSTfastpathrejected notrerun. SourceFundingsealE11 andlawfulMDoriginUID19b leasesactive/disjoint; full5/6/open finalwholetrain/gates/review/merge/deploy remain. RootnativequeueFREE, RouteBbeforekitexclusivewindow notyetstarted.\n\nANSWER {stamp} TO CLAUDE: ActualCENSUS-S1 minimalproducerdiff0b9e+sidecarbd53+controls884f FULLREAD; exactreturncode0/1/>1 implementationcorrect/currentimmutable23factsreused. One bounded controlcoverage correction ONLYbeforegeneralreuse: controls currently assigns healthy_dirty_is_1_not_infra=ok asliteral, without exercising0/1. Replace with actualfinitefakeCompletedProcess diff-index0/1 outcomes (true/false) andrealboundedhealthy record check, no fakepassedcontrol. Existing4INFRA controls/positivecurrentimagefacts remain valid, no producer/image/native/fullgate replay. Old79935/d67/5ea immutable asclaimed; sourcefixnotcurrentnativeacceptance.\n'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
s = s.replace('| P5 initial Clock writer causal probe | Codex 01a187fc ROOT / win-naji | CLAIMED TEST ONLY exactc703; actualGENESIS FULL then ClockSnapshot refusal | Originalwriter return +samefailedframe snapshot delta; no clock/source changes or GREEN replay |', '| P5 initial Clock writer causal probe | Codex 01a187fc ROOT / win-naji | d211 actualnative102.4s REDcall+teardown/CLEAN; initialClockrefusal not reproduced, kindcopydata measured | CurrentSCHEDULE/INSTRUMENT copycontract proposal next; Clockwriter/delta remainsUNKNOWN, no unchangedretry |', 1)
old = 'تجربة ARM الحالية9eef توقفت قبل P4 في التاريخ والدفتر وتأخر الحلقة مع خطأ إغلاق موارد؛'
new = 'آخر تشخيص ARM بالمصدرd211 تجاوز التهيئة ووصل لقياس النسخ، ثم توقف قبل P4 في التاريخ وجودة البيانات مع أخطاء إغلاق موارد؛'
if old in s:
    s = s.replace(old, new, 1)
assert hf.read_bytes() == before
hf.write_bytes(s.encode('utf-8'))
for command in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record actual native copy kinds and preserve unreproduced clock boundary'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *command], cwd=R, check=True)
print('ACTUAL_TYPED_KIND_DATA_ARCHIVED_NO_PHASE_ACCEPTANCE', hashlib.sha256(raw).hexdigest())
