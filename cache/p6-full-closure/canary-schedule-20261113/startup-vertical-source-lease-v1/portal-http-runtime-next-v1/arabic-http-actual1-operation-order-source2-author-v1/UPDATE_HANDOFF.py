from pathlib import Path
import hashlib
import json
import subprocess
from datetime import datetime, timezone

W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-portal-arabic-assets')
E = Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/arabic-http-actual1-operation-order-source2-author-v1')
HF = W / 'docs/HANDOFF.md'
before = HF.read_bytes()
lines = before.decode('utf-8').splitlines(keepends=True)
markers = ('PORTALARABIC_ASSETS CURRENT', '| P6 early local Arabic portal assets |', '- المرحلة٦ مفتوحة.')
def chosen(s):
    return markers[0] in s or s.startswith(markers[1]) or s.startswith(markers[2])
assert all(sum(marker in s if i == 0 else s.startswith(marker) for s in lines) == 1 for i, marker in enumerate(markers))
base = subprocess.run(['git', 'show', 'e1111ef8823f82b8884b145ad31afc16c83b39bd:docs/HANDOFF.md'], cwd=W, check=True, capture_output=True).stdout
assert b''.join(s.encode('utf-8') for s in lines if not chosen(s)) == b''.join(s.encode('utf-8') for s in base.decode('utf-8').splitlines(keepends=True) if not chosen(s))
replacements = {
    markers[0]: 'ANSWER ' + datetime.now(timezone.utc).isoformat() + ' TO ROOT / CODEX-P5: PORTALARABIC_ASSETS CURRENT SOURCE2_OPERATION_ORDER_REPAIRED_STATIC_ONLY_ACTUAL_FIRST1_RED_RETAINED. Same sourcefix commit carries app5e0cd363 declarationorder-only/ARCH23d02d38 finiteCodeType graph + AGENTS/ledgerlesson + ownHF; all22capsule name/owner/member/valueexpressions and allproductfunction/classbodies byte/ASTheld. All15local capsule modulebinding dependencies nowdeclaredbeforecapture; pureoriginalAST/CodeType healthy+normalizedPASS/fiveforwardmutantsREFUSED4179153f. Ruff2/format2/strictMypy2/ASTcompile2PASSf0ec4cc6; wholebyte/ASTinverses/sourceproofabfabfd3 atH/arabic-http-actual1-operation-order-source2-author-v1/f1/SOURCE_PROOF.json; effective6/fixedfixtures/old103selectors+payloads+oracles/unit04bb/security9399held/noreservedrequest/all109=old103+newARCH6. OriginalactualFIRST1ec4d0P1F/CLEAN anddiagnosis2869preserved; no runtimecure/currentPG/remaining102/newARCH6run. BEFOREclaimcarrier e1111ef8/claimf1ed0064; freezeCP follows thiscommit, RootownsPR/mainHF/windows. NEXT independentSOURCE2delta/currentPG thenoriginalfailed1FIRST underRootwindow; onlyifgenuinePASS proceedremaining102+newARCH6+concretelyaffectedlegacy originalcontexts. No productimports/pytest/Docker/build/SSH/native. Whole90/native/default/TLS/cohort/gates/main/release/full6OPEN.',
    markers[1]: '| P6 early local Arabic portal assets | RootP6Codex01a1d35d-6f16 / p6_http_source SOURCE2 frozen aftercommit → Root review/runtime custody / win-naji; [Draft199](https://github.com/prositesa/crypto/pull/199) | SOURCE2 repaired app orderonly + ARCH finite22/15 graph: static2PASSf0ec/pureASTPASS4179/proofabfabfd3/byte+ASTinverses; samefixdocs2. Old103/unit04bb/security9399 held; newARCH6UNRUN. ActualFIRST1 priorRED0P1F/CLEANec4d preserved, no runtimecure. NEXT frozenCP→independentdelta/currentPG→failed1FIRST→remaining102/new6/affectedlegacy onlyafterPASS; whole90/native/default/full6OPEN. |',
    markers[2]: '- المرحلة٦ مفتوحة. صُحح ترتيب سجلات هوية الواجهة الخمسة التي سببت فشل أول تشغيل؛ بقيت أجسام المنتج والاختبارات السابقة وشروط الهوية كما هي. نجحت فحوص المصدر وضوابط الترتيب، وسُجل الدرس في تعليمات العمل وسجل الأخطاء بنفس الإصلاح. الخطوة التالية مراجعة النسخة المجمدة ثم إعادة الحالة الفاشلة أولًا؛ لم يثبت نجاح التشغيل بعد، وبقية واجهة الويب ومسار PAPER والقبول الشامل لم تُغلق.',
}
out = []
for line in lines:
    match = next((m for m in markers if (m in line if m == markers[0] else line.startswith(m))), None)
    if match is None:
        out.append(line)
    else:
        ending = '\r\n' if line.endswith('\r\n') else '\n' if line.endswith('\n') else ''
        out.append(replacements[match] + ending)
after = ''.join(out).encode('utf-8')
assert b''.join(s.encode('utf-8') for s in after.decode('utf-8').splitlines(keepends=True) if not chosen(s)) == b''.join(s.encode('utf-8') for s in lines if not chosen(s))
(E / 'f1/HANDOFF_BEFORE.bin').write_bytes(before)
HF.write_bytes(after)
proof = {'before': hashlib.sha256(before).hexdigest(), 'after': hashlib.sha256(after).hexdigest(), 'only_own_three_lines': True, 'all_other_HF_bytes_held_against_claimcarrier': True, 'sourcefix_same_commit_docs2': True}
(E / 'f1/HANDOFF_UPDATE.json').write_text(json.dumps(proof, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps(proof, ensure_ascii=False))
