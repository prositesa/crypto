"""Extract only bounded actual observer notes and prepare the exact terminal HF event."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import re
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-current-status-startup'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'root-rpc-observation-qualification-v1'
N = E / 'DIAG-P6-STARTUP-RPC-OBSERVE2-A'
H = '7ec158321c7a5d96eea2d5c55246182999484eff'
T = 'a1714e64c2e5a03d0527f17cebfb192ec36901f6'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
actual_path = N / 'ROOT_ACTUAL_RESULT.json'
actual = json.loads(actual_path.read_bytes())
assert actual['head'] == H and actual['tree'] == T
assert actual['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and actual['included_RAW_and_all_metadata_before_after_exact']
assert actual['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING'
artifacts = actual['actual_artifacts']
rawpath = N / 'actual-results/pytest-A.log'
raw = rawpath.read_bytes()
assert sha(raw) == artifacts['pytest-A.log']['sha256']
rows = []
observer_failure_notes = []
for index, line in enumerate(raw.decode('utf-8').splitlines(), 1):
    match = re.fullmatch(r'\s*E\s+native fixture RPC observation: (\{.*\})\s*', line)
    if match:
        row = json.loads(match.group(1))
        assert set(row) == {'rpc_done', 'rpc_cancelled', 'rpc_frames_kind', 'rpc_frames', 'rpc_exception_type', 'requests_count', 'root_granted', 'native_present', 'reply_formats'}
        assert all(type(row[key]) is bool for key in ['rpc_done', 'rpc_cancelled', 'root_granted', 'native_present'])
        assert type(row['requests_count']) is int and row['requests_count'] >= 0
        assert row['rpc_frames_kind'] in {'traceback', 'stack'}
        assert row['rpc_exception_type'] is None or re.fullmatch(r'[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+', row['rpc_exception_type'])
        assert isinstance(row['rpc_frames'], list) and len(row['rpc_frames']) <= 8
        for frame in row['rpc_frames']:
            assert set(frame) == {'file', 'function', 'line'}
            assert all(type(frame[key]) is str for key in ['file', 'function'])
            assert type(frame['line']) is int and frame['line'] > 0
        assert isinstance(row['reply_formats'], list) and len(row['reply_formats']) <= 8
        assert set(row['reply_formats']) <= {'brain.status-current.reply.v2', 'brain.status-current.denied.v2', 'unrecognized-format'}
        rows.append({'raw_line': index, 'observation': row})
    elif re.fullmatch(r'\s*E\s+native fixture RPC observation failed\s*', line):
        observer_failure_notes.append(index)
observations = {'source_head': H, 'raw_sha256': sha(raw), 'actual_outcomes': actual['outcomes'],
                'notes': rows, 'fixed_observer_failure_note_lines': observer_failure_notes,
                'classification': 'ACTUAL_METADATA_BEFORE_CLEANUP_NO_CAUSE_OR_CURE_INFERRED',
                'scope': 'FAILED2_OBSERVATION_ONLY_NO_PRODUCT_OR_PHASE_ACCEPTANCE'}
notespath = N / 'ACTUAL_RPC_OBSERVATIONS.json'
assert not notespath.exists()
notespath.write_text(json.dumps(observations, indent=2) + '\n', encoding='utf-8')
sourcepath = B / 'root-homes-pin-repair-v1/rpc-observation-source-commit-v1/RESULT.json'
assert sha(sourcepath.read_bytes()) == '60985f374eda95929af201539eeb3c06c2f5000ae49fde9544981b96eb7270b1'
source = json.loads(sourcepath.read_bytes())
assert source['head'] == H and source['tree'] == T
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
head = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'], cwd=W, env=env).decode().strip()
assert head == H
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=W, env=env).strip()
assert all(sha((W / name).read_bytes()) == value for name, value in source['source_pins'].items())
pgpath = E / 'pregate/RESULT.json'
pg = json.loads(pgpath.read_bytes())
assert pg['head'] == H and pg['tree'] == T and pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact']
actual_summary = f"Actual observation failed2-only diagnostic source H{H}/T{T}/2513 exit={actual['exit']}, outcomes={json.dumps(actual['outcomes'], sort_keys=True)}, verdict={actual['verdict']}, CLEAN/all2513 before-after exact, seconds={actual['seconds']}; ROOT {sha(actual_path.read_bytes())}, receipt {artifacts['receipt.json']['sha256']}, raw {sha(raw)}. Original defaultPG GREEN{len(pg['actual_affected_paths'])} SHA{sha(pgpath.read_bytes())}. "
note_summary = [{'rpc_done': row['observation']['rpc_done'], 'rpc_cancelled': row['observation']['rpc_cancelled'],
                 'exception_TYPE': row['observation']['rpc_exception_type'], 'requests_count': row['observation']['requests_count'],
                 'root_granted': row['observation']['root_granted'], 'native_present': row['observation']['native_present'],
                 'reply_formats': row['observation']['reply_formats'],
                 'structural_frames': [{'function': frame['function'], 'line': frame['line']} for frame in row['observation']['rpc_frames']]} for row in rows]
note_text = 'Actual before-cleanup metadata notes=' + str(len(rows)) + ', fixed observer-failure notes=' + str(len(observer_failure_notes)) + ', packet SHA' + sha(notespath.read_bytes()) + '; ' + json.dumps(note_summary, sort_keys=True) + '. '
if actual['exit'] == 0:
    disposition = 'The previous failure did NOT REPRODUCE on this measurement. An after-failure observer cannot prevent the original failure; missing cause remains UNKNOWN, no cure claimed. STOP for Root disposition.'
else:
    disposition = 'Actual RED preserved. STOP/report Root and SafeBox owner with exact primary notes/stack/exception TYPE; no automatic product, source, timeout, budget or harness edits.'
remaining = (' Observation1 CPc3f547/source1ec76/static3f354/proofcfc72/RootSOURCE_C0b116 reused; all101 businessassertion/payload/cleanup/50ms exact. '
             'MF FILEdf3→1ec ONLY/newMF633609b6, all321physical/byteinverse/deepTOML/kinds/PIN/INVARIANT/order/7locks proof414ef8ff held. '
             'Prior newpipe1 PASS6a1fb, original unconfirmed2 FAIL2/CLEANcdfed/rawaca and repairedCore4 PASS98fd/original4F2P9e25 remain distinct/historical; no old1/4/6 replay. '
             'Original243 remains INTERRUPTED/UNQUALIFIED/INCOMPLETE INFRA3/137/strictsummaryABSENT, receipt2a4a/cleanup3854, no whole250 or complete243 result inferred. '
             'No remaining237/235/formal54/native/default/cohort/portal/VERSION/finaltrain/merge/deploy/full6 acceptance. '
             'Samepath answers2b73 qualifiedd4cce: real-account sign-ins/captures/canaries/L0L1 probes BLOCKED until P7/P8 acceptance, no early sign-in/auth credit. '
             'CurrentW source33 unchanged; same delegated p6_gate_orchestrator exclusive Git/index/HF/MF until explicit clean release to Root, authors HOLD, Parent PortalW separate. '
             'PR193 OPEN/DRAFT/noautoMerge, latest sync99892 LOCK_HELD/cache mirror UNCONFIRMED/no break.')
state = actual_summary + note_text + disposition + remaining
prefix = '- حُفظ رصد محدود لخادم اختبار الخزنة مع إبقاء الخطأ الأصلي والمهلة والتأكيدات كما هي.'
hf = (W / 'docs/HANDOFF.md').read_text(encoding='utf-8')
assert sum(line.startswith(prefix) for line in hf.splitlines()) == 1
event = {'expected_head': H, 'evidence_leaf': 'rpc-observation-result-commit-v1', 'stage_files': [],
         'source_pins': source['source_pins'], 'now': 'ANSWER ' + datetime.now(timezone.utc).isoformat() + ' TO ROOT / STARTUP AUTHORS: CURRENTSTARTUP ' + state,
         'row': '| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / delegated p6_gate_orchestrator WGit/HF / win-naji; codex/p6-current-status-startup | ' + state + ' [Draft PR193](https://github.com/prositesa/crypto/pull/193). |',
         'summary_prefix': prefix,
         'summary': ('- سُجلت نتيجة حالتي رصد خادم الخزنة مع حفظ بياناته المحدودة قبل التنظيف وثبات المصدر. توقف التنفيذ لتشخيص المالك؛ الرصد لا يُعد إصلاحًا، ومحاولة٢٤٣ وقبول المرحلة٦ ما زالا غير مكتملين، والتسجيل الحقيقي مؤجل إلى قبول٧و٨.' if actual['exit'] else '- لم يتكرر الفشل في محاولتَي الرصد المحددتين؛ السبب لم يُثبت، وإضافة الرصد اللاحقة للخطأ ليست إصلاحًا له. توقف التنفيذ لتقييمRoot؛ محاولة٢٤٣ وقبول المرحلة٦ ما زالا غير مكتملين.'),
         'commit_message': 'docs: preserve actual failed2 RPC observation and stop for owner disposition',
         'scope': 'ACTUAL_SCOPED_OBSERVATION_ONLY_STOP_NO_CAUSE_CURE_OR_PHASE_ACCEPTANCE'}
eventpath = R / '_wf/codex-01a187fc/startup_rpc_observation_terminal_event_20261113.json'
assert not eventpath.exists()
eventpath.write_text(json.dumps(event, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'event': str(eventpath), 'event_sha256': sha(eventpath.read_bytes()), 'notes_sha256': sha(notespath.read_bytes()), 'actual_notes': rows, 'actual_result_sha256': sha(actual_path.read_bytes()), 'outcomes': actual['outcomes']}))
