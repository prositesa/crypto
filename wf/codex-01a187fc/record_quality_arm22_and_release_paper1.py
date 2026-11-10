from pathlib import Path
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
raw_result = (Q / 'DIAG-QUALITY389-ARM22-A/ROOT_ACTUAL_RESULT.json').read_bytes()
assert hashlib.sha256(raw_result).hexdigest() == 'a217d7a021103314ce208d3b2f7bce1b3c4fb09a323e8b36396fd49506afcb30'
r = json.loads(raw_result)
assert r['exit'] == 0 and r['outcomes'] == {'passed': 22} and r['included_RAW_and_all_metadata_before_after_exact'] and r['router']['removed']
selectors = ['tests/unit/service/test_native_paper_market_refresh.py::test_actual_positive_rtt_market_full_fills_once_and_retains_original_oms_debt']
path = Q / 'ROOT_389_PAPER1_SELECTORS.json'
assert not path.exists()
path.write_text(json.dumps(selectors, indent=2) + '\n', encoding='utf-8')
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
old = 'RootRELEASES FIRSTnativewhole22 boundeddiagnostic OWNrun-quality-389-arm22/source389/officialrouter-pytest canonical845diagnostic/originalroot.3/int22/strictcleanup; queueFREE/no protectedRolewindow.'
assert text.count(old) == 1
text = text.replace(old, 'ActualFIRSTnativewhole22 TERMINAL22PASS0other0deselected/45.1s/aarch64Py3.14.8/CLEAN/completeTRUE/removedTRUE/a217d7a0; Sourcepublic2563RAW+all2564metadataheld, courier2563/skipped0/soleprotectedNAMErefused1/physicalUNQUALIFIED. RootRELEASES ONEoriginalactual_positive_rtt_market_full_fills_once_and_retains_original_oms_debt onCHANGEDqualitysource389 OWNrun-quality-389-paper1-arm labelDIAG-PAPER-QUALITY389-ARM-A/official845diagnostic/native.3/originalselectors+policies+clock/frame/dataheld; no old14/19/firstPRIMARYdispatch. Actualfrontier/cause/targetresult next, no performance/acceptedorder/fullphasecreditfromcopycontrols. NoSI9protectedwindow.', 1)
states = {
 'P5 PRICE native target integration': '389actualFIRSTnative22PASS/a217d7a0/45.1s/CLEAN/removedTRUE/public2563RAW+metadata2564held; correctedlocal1PASS+held21 reused. ONEchangedoriginalPAPERtarget released ownrun-quality-389-paper1-arm; actualreadiness/acceptedorder/financialfrontier unknown until terminal. Old3de1F1E/51721P1F preserved; full5OPEN.',
 'Phase 5 full closure': 'OPEN. Historical8d7startup/P4 before firstorderREFUSED retained. Currentquality389 localchanged1PASS+held21 andFIRSTnative22PASS/a217d7a0/CLEAN/removed; ONEchangedoriginalPAPERtarget nowdispatching. Old3dePAGE1F1teardownE/public499+499pagesPUBLISHED/currentnewreadiness unknown. E11S9source active; actualacceptedprotectedorder/effectreceiver/nonemptyrecovery/defaultService/MV/E17-19/fullV/finalgates/review/verifiedmerges/deploy/acceptanceOPEN. No capital decision pending.'
}
lines = text.splitlines(keepends=True)
for title, state in states.items():
    hits = [i for i, line in enumerate(lines) if line.startswith('| ' + title + ' |')]
    assert len(hits) == 1
    lines[hits[0]] = f'| {title} | Root01a187fc / win-naji | {state} |\n'
hits = [i for i, line in enumerate(lines) if line.startswith('- نجحت الحالة المصححة لنسخ بيانات السوق على Linux التطوير')]
assert len(hits) == 1
lines[hits[0]] = '- نجحت الحالات٢٢ لإصلاح نسخ بيانات السوق على معمارية الراوتر، مع تطابق المصدر واكتمال تنظيف الفحص. يبدأ اختبار التداول الأصلي على المصدر المصحح لقياس الأثر؛ قبول الأمر والنتيجة المالية والاستعادة والتشغيل الكامل ما زالت باقية.\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Measure original paper target after native quality controls pass'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'), check=True)
