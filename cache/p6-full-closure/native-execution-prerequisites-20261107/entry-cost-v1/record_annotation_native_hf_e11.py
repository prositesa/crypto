from pathlib import Path
import subprocess

W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-entry-cost-frontier')
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip() == '93aacbf414f6253377b05836700de6ea5ec2a714'
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W, text=True)
p = W / 'docs/HANDOFF.md'
before = p.read_bytes()
lines = before.decode('utf-8').splitlines()
changed = 0
for i, line in enumerate(lines):
    if line.startswith('E11 / e11_takeover / win-naji CURRENT ANNOTATION_COST_DIAGNOSTIC '):
        lines[i] = ('E11 / e11_takeover / win-naji CURRENT ANNOTATION_COST_DIAGNOSTIC ACTUAL_TERMINAL_INTENTIONAL_RED1/CLEAN37.76s/source93a/headtreeindexsame/complete. '
                    'RootONEreviewb1f28a46/currentPG171CLEAN held, ROOT-ENTRY-ANNOT93A-DIAG-ARM cut30.0126s/42853events/no mismatch/no missingframe/UNKNOWN0/oneoriginalcase incomplete. '
                    'Actual19860completedlookups7.946084572s nestedinclusive; directBaseModel4entriesZEROcalls, soHOSTfreshshortcut irrelevant. '
                    'Joinedresultdb7c62c1 mapsALL60/31active: day_openings34 1.375s/states43 1.291s/ledger29 .734s/previoushash39 .669s/venues46 .639s. '
                    'All31active HOSTfreshslower thanchecked, weightedHOSTsaving0 (notnativeprediction); no freshfallback patch. '
                    'Read-only nextpreciseproposal592318eb: NEWmetadata directIdentity comparator+onecall keepsALLsamecompiled/MRO/hook/function/Code checks EACHlookup, nonmodelsolddefinition exact;19HOSTparity/getter0/96classes verified, modest/noisy HOSTgain only/no nativeperformancepromise. '
                    'SOURCELEASE_PENDING/no productedit/no furtherprofiling; this diagnosticbranch NEVERMERGE. '
                    'Alloriginalcase/product/oldtests/sourcecode e896 unchanged; no originalENTRYtestpass or ACTIVE/default/full5-6 acceptance. Originale896cap100k/3.175s result retained. '
                    'Result-onlyHFcarrier after terminal; Root owns nextsourcelease/review/nativequeue.')
        changed += 1
    elif line.startswith('| Native PAPER ENTRY bounded cost diagnostic |'):
        lines[i] = ('| Native PAPER ENTRY bounded cost diagnostic | Root coordination / E11 observer/result / win-naji / NEVERMERGE | '
                    'ACTUAL93a/CLEAN intentionalRED30scheckpoint,19860complete schema lookups7.946s/noUNKNOWN/no mismatch; joineddb7c62c1 confirms unuseddirectmodels/no hotHOSTfreshwinner. '
                    'Tiny directIdentitymetadata comparison proposal592318eb underRootleasepending; NOproductedit/nativeacceptance/wholephasegrade. Olde896raw/test/allproduct retainedexact. |')
        changed += 1
    elif line.startswith('- قياس تكلفة ENTRY المحدود أثبت'):
        lines[i] = '- قياس تكلفة ENTRY المحدود على الراوتر وصل إلى٣٠ثانية وأحصى١٩٬٨٦٠فحصًا لتعريف المخططات بكلفة٧٫٩٤٦ثانية متداخلة مع الترميز. استُبعد مسار إنشاء مخططات جديدة لعدم وجود مكسب مثبت؛ مقترح مقارنة المراجع مباشرة يحفظ كل الحراس ويحتاج تنفيذًا وفحصًا. لا يُحسب التشخيص نجاحًا للأوامر أو المرحلتين.'
        changed += 1
assert changed == 3, changed
assert p.read_bytes() == before
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
