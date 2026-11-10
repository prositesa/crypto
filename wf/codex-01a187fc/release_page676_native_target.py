from pathlib import Path
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
pg = json.loads((Q / 'page-pin-repair-v1/current-pregate/RESULT.json').read_bytes())
assert pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact'] and pg['physical_included_count'] == 2563
assert pg['head'] == '67681bb8380c209ffbd70c0179a0f241ab149d23' and len(pg['actual_affected_paths']) == 207
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
old = 'RootNOWcurrentDEFAULT3da9PG ownrun-quality-page676-pg/public2563+metadata2564/protectedUNQUALIFIED; ONLYoriginalPAPERtarget after actualqualification, no22replay.'
assert text.count(old) == 1
text = text.replace(old, 'Current676DEFAULT3da9PG TERMINAL0/CLEAN/public2563RAW+all2564Gitmetadataheld/207actualToolpaths/protectedphysicalUNREAD_UNQUALIFIED. RootRELEASES ONLYsameoriginalPAPERtarget DIAG-PAPER-PAGE676-ARM-A OWNrun-quality-page676-paper1-arm/canonical845diagnostic/officialrouter-pytest/native.3; newcompile-onlyPAGE7guard mustpass onfrozenactual676 BEFOREcourier, no original14/19/22/firstPRIMARYreplay. Exact4product+wholequality22testbytes389held/native22PASS reused. Old389pin1FAIL4b67 preserved; actualcurrentfrontier next/no performanceclaim.', 1)
lines = text.splitlines(keepends=True)
states = {
 'P5 PRICE native target integration': '676 currentDEFAULTPG0/CLEAN/public2563RAW+metadata2564held/protectedUNQUALIFIED +compile-onlyPAGE7guard. ONLYoriginalPAPERtarget released ownrun-quality-page676-paper1-arm; exactproduct4+quality22source389/native22PASS reused. Old3891FAILpin4b67 preserved, currentreadiness/financialfrontierunknown/full5OPEN.',
 'Phase 5 full closure': 'OPEN. Quality389 actualnative22PASS retained; Source676 EXACTPAGEpin762→772 +compile-onlyguard/defaultPG0, ONLYsameoriginalPAPERtarget running current676. Original389observer1FAIL4b67 and3dePAGE1F1E/pages499+499 retained. Historical8d7furtheststartup/P4 beforefirstorderrefused retained. Actualacceptedprotectedorder/effects/nonemptyS9/defaultService/MV/E17-19/fullV/finalwholegates/review/verifiedmerges/deploy/acceptanceOPEN; no capitaldecision awaitsuser.'
}
for title, state in states.items():
    hits = [i for i, line in enumerate(lines) if line.startswith('| ' + title + ' |')]
    assert len(hits) == 1
    lines[hits[0]] = f'| {title} | Root01a187fc / win-naji | {state} |\n'
hits = [i for i, line in enumerate(lines) if line.startswith('- نجحت حالات نسخ بيانات السوق٢٢ على معمارية الراوتر')]
assert len(hits) == 1
lines[hits[0]] = '- نجحت حالات نسخ بيانات السوق٢٢ على معمارية الراوتر. تصحيح رقم السطر في الرصد اجتاز الفحص الساكن والتحقق المبكر للنقاط السبع؛ اختبار التداول الأصلي يبدأ على المصدر المصحح، والنتيجة المالية والأمر المقبول والتشغيل الكامل ما زالت غير مثبتة.\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Run original paper target with qualified corrected observer pin'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'), check=True)
