from pathlib import Path
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2'
fixed = json.loads((Q / 'page-pin-repair-v1/SOURCE_COMMITTED.json').read_bytes())
assert fixed['head'] == '67681bb8380c209ffbd70c0179a0f241ab149d23' and fixed['static3'] == 'GREEN'
assert [item['exit'] for item in fixed['proof']['compile_only_no_product_import_guard_results']] == [0, 2, 0]
raw_image = (B / 'image-data-rebind/UID_IMAGE_DATA_FROZEN.json').read_bytes()
assert hashlib.sha256(raw_image).hexdigest() == '10d78de5ee2e1597d8d400eb4349e08e3e74965ba40fef6a48d77b954d35af3f'
image = json.loads(raw_image)
assert image['head'] == '1d1d08a8f9aa0c4bda2a0d2bba749451450e63ea'
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
lines = raw.decode('utf-8').replace('\r\n', '\n').splitlines(keepends=True)
hits = [i for i, line in enumerate(lines) if line.startswith('ANSWER ') and 'Root01a187fc takes SAMEqualityauthorW claim' in line]
assert len(hits) == 1
lines[hits[0]] = 'ANSWER 2026-11-10 14:20 UTC TO ROOT: Rootpersonal EXACTPAGEpin repair Source67681bb8380c209ffbd70c0179a0f241ab149d23/treebe97a10f CLEAN/PUSHED; SourceOperations._complete wholeASTexact3de (old762/current772), wholeobserverfileinverseONEpin/6masks+producerheld/no product/callback/clock/deadline/datachange. Newfrozencompile-only7preflight original3de0/wrong389expectedREFUSAL2/repaired0, wiredexistingRootboundedworkflow BEFOREnative; no canonicalgatefork/tooloverride. ConfiguredSTATIC3GREEN. Nativequality22PASSa217 unchanged product4+quality22source389 reused, oldPAPER3891FAIL4b67 atpinpreserved/no currentfrontier. RootNOWcurrentDEFAULT3da9PG ownrun-quality-page676-pg/public2563+metadata2564/protectedUNQUALIFIED; ONLYoriginalPAPERtarget after actualqualification, no22replay. CurrentP6 imageDATA Source1d1d08a8f9aa0c4bda2a0d2bba749451450e63ea/treed6c0a47f CLEAN/PUSHED/packet10d78de5; Rootexact11DATAdiff+derivedoracleREAD,27native135asserts/stopped9/cleanup/budgets/allfunctionsASTinverseheld; actualrecordformat literalrootc4 closedmatch, no relaxedparser. Sourcepayload194 unchangedc4 proof0d64/actualimageHEADc4 distinctcontrolhead1d; actualS1new9d92/23PASS held. RootNOWcurrentDEFAULTPG ownrun-p6-image1d-pg/all2512RAW, UIDuniquegovernedcacheKIT/table successor preparationongoing no moretrackededit. Same current-source qualification, no Role/operatorACK/transport/useract/Claudeinbox/fullphasecredit.\n'
states = {
 'P5 PRICE native target integration': 'Root676 EXACTPAGEobserver762→772/wholeinverse/SourcecompleteASTheld/STATIC3GREEN; compile-onlyPAGE7guard original0/wrongREFUSAL2/fixed0. CurrentDEFAULTPG released ownrun-quality-page676-pg; ONLYoriginalPAPERcaseafterqualification. Fourproduct+quality22same389/native22PASS reused, oldpin1FAIL4b67 preserved, no performance/full5credit.',
 'P6 SI9 authenticated initialization and recovery': 'ImageDATAcontrol1d frozen10d78/static3GREEN/exact11DATALiterals+oracle70b99d09/27native135asserts/cleanupheld;194imagepayloadinputs Gitexactbuiltc4. Actualimagec4 BUILD0/new9d92/168741376/S1CENSUS23PASS56e6 retained. RootcurrentDEFAULTPG ownrun-p6-image1d-pg; UIDuniqueKIT/tablecacheprepareonly. Actualcontrols/Rootroles/operatorreview/lifecycle/finalgates/merge/deploy/full6OPEN.'
}
for title, state in states.items():
    hits = [i for i, line in enumerate(lines) if line.startswith('| ' + title + ' |')]
    assert len(hits) == 1
    lines[hits[0]] = f'| {title} | Root01a187fc / UID finite KIT preparation / win-naji | {state} |\n'
hits = [i for i, line in enumerate(lines) if line.startswith('- نجحت الحالات٢٢ لإصلاح نسخ بيانات السوق على معمارية الراوتر')]
assert len(hits) == 1
lines[hits[0]] = '- نجحت حالات نسخ بيانات السوق٢٢ على معمارية الراوتر. اختبار التداول توقف قبل القياس عند رقم سطر قديم في أداة الرصد؛ صُحح الرقم وحده بعد إثبات تطابق الدالة، وأضيف تحقق مبكر لسبع نقاط. التأهيل الحالي ثم الاختبار الأصلي التالي باقيان؛ لا نتيجة أداء جديدة أو أمر مقبول مثبت بعد.\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Qualify repaired PAGE observer and exact current image data bindings'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'), check=True)
