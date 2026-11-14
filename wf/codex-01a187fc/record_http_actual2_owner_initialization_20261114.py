from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-http-runtime'
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/actual2-repair-author-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
checkpoint = E / 'checkpoint-001-final-source3/CHECKPOINT.json'
data = json.loads(checkpoint.read_text(encoding='utf-8'))
assert sha(checkpoint.read_bytes()) == '379a83cc7fd376bd27caa8eb7e63f0fd428edf90eb1c6a1992f302ae0aeb6917'
assert {p:sha((W/p).read_bytes()) for p in data['sources']} == data['sources']
path = W / 'docs/HANDOFF.md'
raw = path.read_bytes()
text = raw.decode('utf-8')
lines = text.splitlines()
matches = [line for line in lines if ' PORTALHTTPRUNTIME ACTUAL2 REPAIR SOURCE_START;' in line]
assert len(matches) == 1
now = (
    'ANSWER ' + datetime.now(timezone.utc).isoformat()
    + ' TO ROOT / CODEX-P5: PORTALHTTPRUNTIME ACTUAL2 REPAIR SOURCE3_FROZEN; '
    'SBox/win-naji/SAME195 HTTPW source3+ownGitHF, claim2806/f3f49b72. '
    'HTTP/actual2-repair-author-v1/checkpoint-001-final-source3/CHECKPOINT.json '
    'SHA379a83cc7fd376bd27caa8eb7e63f0fd428edf90eb1c6a1992f302ae0aeb6917: '
    'init0e1e05d2/app1659611e/test_app12e156e7 FROZEN/HOLD. '
    'Exact3 Ruff/format/strictMypy PASSd1a4fcde, PROOF71b46ec5/byteinverseab2bf115/selectors523f126e. '
    'Bothliteralplans restored; no moduleExpr call or headerdonor at import. '
    'Declarative immutable10headers/body33 EXACT C02ad canonical original values. '
    'Original _SAFE_RESPONSE fn/code/operand tuple once-retained with no reassignment; '
    '_safe_error/_Runtime._refused/_sources and all3factory bodies byte/AST exact. '
    'Genuine _HTTP/_Runtime ctor prefix _sources then sealed initialization BEFOREalloldfields/effects: '
    'originaldeclaring guard, originalheaderfn, guardagain, sourcesagain, equality to retainedoperands. '
    'No late requestrecapture/authorityflag, disguisedassignment, hygiene/grant/test waiver. '
    'Security/fixture/scope/trip and old52/safeoperand2/wholeoldtest_app prefix exact. '
    'Append2functions/3literalcases original donor/operand drift via actualprofile, '
    'zeroForeign/Native and restoredgenuineconstructor; all3runtimeUNRUN. '
    'Original NORMAL66-A12608PASS2FAIL/CLEAN/f8c61256/eac169/all2542 remainsRED; B NEVERSTARTED. '
    'Initialstatic001 b19394b6 (2newRuff+newtesttyping) retained then repaired without payload weakening; '
    'freezehelper AnnAssign decorator assumption and prewriteHFmatcher refusal preserved/workflow-only corrected. '
    'Inlineclaim policy rejected beforeeffects; bounded identity-checked workflow succeeded. '
    'Parent source review/currentoriginalPG then failed2/new3/affected safeoperand2+healthy scope only next; '
    'no old12608 replay or fullGREEN inference. Same195 Draft remains not merge-ready. '
    'Disable197/frozen666/healthyfae and healthz2e46 remain separate Root-owned/no edits or integration. '
    'Originalsync59083LOCKHELD1 retained/no mirrorcredit; native/default/cohort/finalIR/gates/merge/release/deploy/full6 OPEN.'
)
text = text.replace(matches[0], now, 1)
rows = [line for line in lines if line.startswith('| P6 actual browser HTTP pairing and private read |')]
assert len(rows) == 1
text = text.replace(rows[0],
    '| P6 actual browser HTTP pairing and private read | RootCodex01a1d35d-6f16 / '
    'SBox ACTUAL2repair +ownTaskGitHF / win-naji; [Draft195](https://github.com/prositesa/crypto/pull/195) | '
    'SOURCE3_FROZEN CP379a83cc init0e1/app165/test12e; exact3staticPASSd1a4fcde/proof71b46ec5/inverseab2bf115. '
    'Old52+safeoperand2/factory3/security/APP2 held; NEW3casesUNRUN. Original66-A12608P2F/f8 RED preserved/BSTOP. '
    'Root review/currentPG then failed2/new3/affected only; no native/full6 or merge credit. |', 1)
old = 'بدأ الإصلاح المحدود بتهيئة المالك قبل أي أثر، مع حفظ قيم الرفض الآمنة والاختبارات السابقة وإضافة٣ ضوابط تهيئة جديدة لم تُشغّل بعد.'
new = 'اكتمل الإصلاح المصدري المحدود ونجح فحصه الثابت؛ حُفظت قيم الرفض الآمنة والاختبارات السابقة، وأضيفت٣ ضوابط تهيئة لم تُشغّل بعد. المصدر مقفول للمراجعة والفحص الأصلي ثم الحالات الفاشلة والمتأثرة فقط.'
assert text.count(old) == 1
text = text.replace(old, new, 1)
assert path.read_bytes() == raw
path.write_text(text, encoding='utf-8', newline='\n')
print(json.dumps({'handoff_before':sha(raw),'handoff_after':sha(path.read_bytes()),'source3_held':True}))
