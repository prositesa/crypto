from pathlib import Path
import hashlib
import json

base = Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure')
original = base / 'frozen_gate.py'
target = base / 'frozen_full_B_retry.py'
run = Path('C:/Users/NSDAA/CRYPTO/.cache/p5-admin-risk-status-current1/P5-RISK-STATUS-FINAL-FULL-full-result.json')
record = json.loads(run.read_text(encoding='utf-8'))
assert record['state'] == 'RED_OR_UNQUALIFIED' and record['source_ZIP_wrapper_image_held']
def reports(value, path=()):
    if isinstance(value, dict):
        for key, child in value.items():
            if key == 'report' and isinstance(child, dict):
                yield path, child
            yield from reports(child, (*path, key))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from reports(child, (*path, str(index)))
raw_A_path = run.parent / 'source/.cache/linux-gate/P5-RISK-STATUS-FINAL-FULL/run-0001/pytest-A.log'
raw_A_lines = [line.removeprefix('LINUX-GATE-RESULT ') for line in raw_A_path.read_text(encoding='utf-8').splitlines() if line.startswith('LINUX-GATE-RESULT ')]
assert len(raw_A_lines) == 1
raw_A = json.loads(raw_A_lines[0])
found = [(path, item) for path, item in reports(raw_A) if 'pytest-A' in path and item.get('outcomes', {}).get('passed') == 46285]
assert len(found) == 1
expected = found[0][1]
assert expected['outcomes'] == {'passed': 46285, 'skipped': 1} and expected['failures'] == []
text = original.read_text(encoding='utf-8')
old = "command=[sys.executable,'-I','-B',str(source/'scripts/linux_gate.py'),'gate','--label',label]"
new = "command=[sys.executable,'-I','-B',str(source/'scripts/linux_gate.py'),'pytest','--leg','B','--label',label,'--','--tb=short']"
assert text.count(old) == 1 and not target.exists()
text = text.replace(old, new)
old = "record.update(state='FULL_GATE_PASS_SOURCE_BOUND' if qualified else 'RED_OR_UNQUALIFIED'"
new = "report=summary.get('steps',{}).get('pytest-B',{}).get('report',{})\nqualified=qualified and report.get('outcomes')==" + repr(expected['outcomes']) + " and report.get('failures')==[] and report.get('deselected')==0 and report.get('skips')==" + repr(expected['skips']) + " and report.get('skip_ids')==" + repr(expected['skip_ids']) + "\nrecord.update(state='FULL_NATIVE_LEG_B_PASS_ONLY' if qualified else 'RED_OR_UNQUALIFIED'"
assert text.count(old) == 1
text = text.replace(old, new)
target.write_text(text, encoding='utf-8')
proof = {'original_full_result_sha256': hashlib.sha256(run.read_bytes()).hexdigest(), 'original_full_state': record['state'], 'retained_A_report_path': found[0][0], 'retained_A_report': expected, 'B_retry_only': True, 'whole_gate_relabelled': False, 'wrapper_sha256': hashlib.sha256(target.read_bytes()).hexdigest(), 'original_wrapper_sha256': hashlib.sha256(original.read_bytes()).hexdigest(), 'changes': ['gate command becomes official pytest leg B only; no selectors, same entire test tree/seed/policy/image/resources', '--tb=short only bounds traceback formatting after original process died in recursive repr_args; assertion verbosity2/oracles unchanged', 'explicit original full-A count/skip-ID/reason equality and official strict GREEN required; no whole-gate label'], 'reason': 'Original full A and strict tools GREEN; B -9/no report. Isolated inferred2 + actual preceding module91 PASS without source change, cause remains OPEN. Retry failed whole B without replaying passed A/tools.'}
(base / 'RISK-FULL-B-RETRY-REASON.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'wrapper': str(target), 'old_A_outcomes': expected['outcomes'], 'skip_ids': expected['skip_ids']}))
