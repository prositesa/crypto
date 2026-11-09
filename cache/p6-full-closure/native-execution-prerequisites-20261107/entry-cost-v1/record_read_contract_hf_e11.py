from pathlib import Path
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-paper-issuer'
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip() == '5db0eb22a6047798179f4268966bc62dcd10f2b2'
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W, text=True)
p = W / 'docs/HANDOFF.md'
before = p.read_bytes()
lines = before.decode('utf-8').splitlines()
changed = 0
for i, line in enumerate(lines):
    if line.startswith('E11 / e11_takeover / win-naji CURRENT SAME149 ACTUAL23D_TERMINAL_RED1'):
        lines[i] = ('E11 / e11_takeover / win-naji CURRENT SAME149 READ_DATA_CONTRACT_PREFLIGHT_COMPLETE/NO_PRODUCT_EDIT. '
                    'Actual23d matchedmarket-onlyRootswap RED1/CLEAN71.48s preserved; allowner/financeflagshealthy, guardstillstrict. '
                    'Costdiagnostic93a actual30s19860lookups7.946s/UNKNOWN0; directmodelsunused/no HOSTfreshwinner, comparator592318 NOT_SELECTED_PENDING_MEANINGFUL_CAUSE perRoot(no source/gatescope for noisy35ms). '
                    'READ contract sourceproof3d5547f9 in existingpaper-read-v1/read-data-contract-v1, pins5db actual149+f92 deliveredREAD44 (notJOURNALWIP): actualStore committedSource2 returns historicaleconomic/riskcoords/ledger only, but financial5Rootrefs ALONE insufficient without originalphysicalpub/cut/fingerprint/digest/return custody. '
                    'Optionalcfg observation iscurrentfullRoot/Task/epoch/horizon permission; DATAreturn under volatile-onlychange MUSTNOTrebaseit or mintENTRY. begin_native_read clearsoldproof; capture/check_executable/Plans/Engine fullRoot guards remainstrict. '
                    'Proposed exactREAD-only financialcurrentness+optionalcfgabsence boundary requiresRootcontract/sourcelease BEFORECODE, nativeUNRUN. '
                    'FinaloriginalACTIVEassert aftercurrent_read cannotbeclosedbyDATAreturnalone; preserveoriginaloracle/explicitcoherentproof debt. No Runtime/Store/UID/source/clock/math/budget/schedule edits. '
                    'NextRootdisposition/precisenodelease then meaningful genuineWriter/market/clock positives+finance/custody/refusal controls; no thirdmarketdiagnostic/old7-104replay/default/fullphaseclaim.')
        changed += 1
    elif line.startswith('| P5 native PAPER issuer producer |'):
        lines[i] = ('| P5 native PAPER issuer producer | UID originalproducer / Root contract+integration+native / E11 actual149 READpreflight | '
                    'CURRENT readset/authorityproof3d5547f9 complete/no codeedit: committedSource2DATA canbe separated fromoptionalcurrentcfg permission onlywith originalphysicalpub/cut/digest/returns; strictconfig/ENTRY/fullRoot retained. '
                    'Rootleasepending; actual23d changedmarketRED preserved, finalACTIVEoracleOPEN. Noisycomparator592318 NOT_SELECTED; actualS9initial7/G1/schema25/clock42 retainedseparately, default/approvedENTRY/fullgates/merge/deploy/5-6OPEN. |')
        changed += 1
    elif line.startswith('- E11: التشخيص الأصلي23d'):
        lines[i] = '- E11: التدقيق حدد فصلًا لازمًا بين قراءة السجل المالي وبين إذن التهيئة الحالي. بيانات السجل لا تحتوي السوق الحي، لكن إذن ACTIVE مرتبط بالجذر والمهمة والمهلة؛ لا يجوز نقله إلى جذر لاحق. مقترح الفصل محفوظ بلا تعديل للمنتج، والتفعيل الحالي وENTRY والقبول الكامل باقية.'
        changed += 1
assert changed == 3, changed
assert p.read_bytes() == before
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')

W = R / '.claude/worktrees/p5-entry-cost-frontier'
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip() == '119baa0960d7ca7ae800eb6fd43882bcc3a672da'
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W, text=True)
p = W / 'docs/HANDOFF.md'
before = p.read_bytes()
text = before.decode('utf-8')
text = text.replace('SOURCELEASE_PENDING/no productedit/no furtherprofiling', 'NOT_SELECTED_PENDING_MEANINGFUL_CAUSE perRoot: noisyweightedHOST35ms insufficientnewproduct/gatescope; no productedit/no furtherprofiling', 1)
text = text.replace('Tiny directIdentitymetadata comparison proposal592318eb underRootleasepending', 'Tiny directIdentitymetadata comparison592318eb NOT_SELECTED_PENDING_MEANINGFUL_CAUSE perRoot', 1)
text = text.replace('مقترح مقارنة المراجع مباشرة يحفظ كل الحراس ويحتاج تنفيذًا وفحصًا.', 'مقترح مقارنة المراجع لم يُعتمد للتنفيذ لأن مكسبه المحلي صغير وغير حاسم؛ المنتج لم يتغير.', 1)
assert text != before.decode('utf-8')
assert p.read_bytes() == before
p.write_text(text, encoding='utf-8', newline='\n')
