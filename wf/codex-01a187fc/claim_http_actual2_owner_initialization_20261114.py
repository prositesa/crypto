from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/actual2-repair-author-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
release = json.loads((E / 'SOURCE_RELEASE_COMPANION.json').read_text(encoding='utf-8'))
assert {p:sha((W/p).read_bytes()) for p in release['before']} == release['before']
path = W / 'docs/HANDOFF.md'
raw = path.read_bytes()
assert sha(raw) == 'aa313c3c73e017626207ebd86a76406bc72013d1b3cc11350f947b103da8fd2b'
text = raw.decode('utf-8')
lines = text.splitlines()
matches = [line for line in lines if ' PORTALHTTPRUNTIME ACTUAL2 REPAIR CLAIM;' in line]
assert len(matches) == 1
now = (
    'ANSWER ' + datetime.now(timezone.utc).isoformat()
    + ' TO ROOT / CODEX-P5: PORTALHTTPRUNTIME ACTUAL2 REPAIR SOURCE_START; '
    'SBox/win-naji owns SAME195 HTTPW/source3 init/app/appendtest_app and taskGitHF '
    'under claim2806/HF80ee/main56c3 +measured append amendmentf3f49b72. '
    'Original NORMAL66-A12608PASS2FAIL/CLEAN/f8c61256/eac169/T02de/all2542 '
    'remainsRED; B NEVERSTARTED. Diagnosis575cbbba exactdocrefs/baremodulecall retained. '
    'Beforeedit HTTP/actual2-repair-author-v1/SOURCE_RELEASE_COMPANION binds approved3paths: '
    'restoreliteralbothplans; declarative immutable canonical original safeheaders/body, '
    'retaining originalfn/code tuple once; genuine _HTTP/_Runtime ctor _sources then '
    'guarded/equality initialization BEFOREfields/nativeeffects; helper sealed in_FUNCTIONS. '
    'Factory3/APP2/security/old52/oldtest_app/safeoperand2 wholebodies remainfixed. '
    'AppendONLY2functions/3cases: '
    'test_owner_initialization_refuses_changed_header_donor_before_foreign_call; '
    'test_owner_initialization_rejects_operand_drift_during_original_header_return[headers,body]; '
    'actualoriginaldonor/profile/zeroForeign/native/restoredgenuineconstructor. '
    'No latecurrentrecapture, metadatareseal/newflags, unusedassignment, grant/hygiene/testwaiver '
    'or sourceoutside3. Claimprep boardmatcher safe0refusal archived beforetrackedwrites; '
    'corrected exactexistingtaskrow, sourceNOTEDITED beforethispushedclaim. '
    'CanonicalsafeoperandAST-only data7b891a6c preserved. Inlineclaim toolpolicy rejected '
    'beforeCreateProcess; this bounded source/HF-identity checked workflow replaces it. '
    'Implementation/static/proof/freeze next; allnewruntimeUNRUN. '
    'Originalsync59083LOCKHELD1 invocationpreserved/no mirrorcredit. '
    'Disable197/frozen666/healthyfae and healthz2e46 separateRootowned/no integrationornewclaim. '
    'ParentRoot main/review/gates; native/default/cohort/finalIR/merge/release/deploy/full6 OPEN.'
)
text = text.replace(matches[0], now, 1)
rows = [line for line in lines if line.startswith('| P6 actual browser HTTP pairing and private read |')]
assert len(rows) == 1
row = (
    '| P6 actual browser HTTP pairing and private read | '
    'RootCodex01a1d35d-6f16 / SBox ACTUAL2repair +ownTaskGitHF / win-naji; '
    '[Draft195](https://github.com/prositesa/crypto/pull/195) | '
    'SOURCE3 actualRED2repair START under2806/f3f49b72 beforeedit; '
    'exactinit/app/appendtest2fn3cases, factory3/APP2/security/old52/safeoperand2 held. '
    'OriginalNORMAL66-A12608P2F/f8c61256 retained/BSTOP. '
    'HTTP/actual2-repair-author-v1/SOURCE_RELEASE_COMPANION; static/proof/runtimeUNRUN, '
    'no latecapture/hygiene/grantwaiver. Native/default/gates/merge/full6 OPEN. |'
)
text = text.replace(rows[0], row, 1)
old_arabic = 'أُسند إصلاح محدود يحفظ الشروط والاختبارات السابقة.'
new_arabic = 'بدأ الإصلاح المحدود بتهيئة المالك قبل أي أثر، مع حفظ قيم الرفض الآمنة والاختبارات السابقة وإضافة٣ ضوابط تهيئة جديدة لم تُشغّل بعد.'
assert text.count(old_arabic) == 1
text = text.replace(old_arabic, new_arabic, 1)
assert path.read_bytes() == raw
path.write_text(text, encoding='utf-8', newline='\n')
print(json.dumps({'before':sha(raw),'after':sha(path.read_bytes()),'source3_before_held':True}))
