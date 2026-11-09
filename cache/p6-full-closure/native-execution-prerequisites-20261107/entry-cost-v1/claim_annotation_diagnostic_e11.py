from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-entry-cost-frontier'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/entry-cost-v1'
expected = 'e89678e0f69cefa8fdddb0b8262c5192ce64c50d'
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip()
assert head == expected
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W, text=True)
hf = W / 'docs/HANDOFF.md'
before = hf.read_bytes()
claim = {
    'status': 'CLAIM_BEFORE_SOURCE',
    'utc': datetime.now(timezone.utc).isoformat(),
    'owner': '/root/e11_takeover / Codex01a187fc / win-naji',
    'parent_release': 'Root explicit annotation-cost diagnostic-only release following HOST6f01, SAME e896 temporary cost branch, NEVERMERGE',
    'head': head,
    'tracked_lease': ['tests/unit/risk/test_native_paper_entry_annotation_cost.py (NEW WHOLE ONLY)', 'docs/HANDOFF.md own claim/result', 'AGENTS.md existing observer lesson only if a new concrete correction is needed'],
    'source_sha256': hashlib.sha256((W / 'src/trader_domain/paper_financial.py').read_bytes()).hexdigest(),
    'hf_before_sha256': hashlib.sha256(before).hexdigest(),
    'scope': 'Same original first ENTRY case unmodified; fixed LOCAL original _codec_schema_adapter START/RETURN60-census indices/UNKNOWN aggregates, outer encode/decode and Source original-bytes only if needed; no values, annotation dumps, owners, frames or generic locals retained;30s checkpoint/100k cap/always diagnostic RED',
    'no_product_change': True,
    'effective_plan_scope': 'Reuse unchanged original Root bounded ENTRY diagnostic P5/AM5 scope and existing current source inputs; no new product capability or specification change',
    'native': 'UNRUN; Parent review/currentPG/Root dispatch only; old e896 raw retained'
}
p = Q / 'ANNOTATION_CLAIM_BEFORE_SOURCE_E11.json'
p.write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8')
sha = hashlib.sha256(p.read_bytes()).hexdigest()
text = before.decode('utf-8')
now = ('E11 / e11_takeover / win-naji CURRENT ANNOTATION_COST_DIAGNOSTIC CLAIM_BEFORE_SOURCE. '
       'Root explicitly releases SAME temporary e896 costW/branch (NEVERMERGE), ONLYnewwhole test_native_paper_entry_annotation_cost.py +ownHF. '
       f'Claim{sha[:8]}; original e896 bounded100001event/3.175s diagnostic retained; actual metadata eligibility work measured, not full ENTRY cause. '
       'HOST60-census6f01 shows only directRootBaseModel favorsfresh but healthyproxy path maynotuseit; no blindproductfix. '
       'Next fixedLOCAL original schema-adapter START/RETURN aggregate60immutableordinal/UNKNOWN counts+inclusiveelapsed; optionalouterencode/decode/originalbytes, no highfrequencydefinition events. '
       'Originalfirstcase/allproduct/oldtest/schedule/policy/guards/budgets exact;30s checkpoint/100k cap; exceptions preserved; alwaysintentionaldiagnosticRED/UNRUN. '
       'OwnHFclaim committed/pushedBEFOREsource; statics/freeze/currentPG/Rootreview/nativeONE next, no targetlaunch byE11.')
text = text.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + now + '\n', 1)
row_prefix = '| Native PAPER ENTRY bounded cost diagnostic |'
lines = text.splitlines()
found = [i for i, line in enumerate(lines) if line.startswith(row_prefix)]
assert len(found) == 1
lines[found[0]] = ('| Native PAPER ENTRY bounded cost diagnostic | Root coordination / E11 annotation diagnostic / win-naji / NEVERMERGE | '
                   f'CURRENT CLAIM_BEFORE_SOURCE{sha[:8]} on e896: NEWwhole annotation aggregate observer only; olde896 actualboundedRED preserved. '
                   '60fixedindices/UNKNOWN/no values/frames/owners/cache; originalENTRY/product exact;30s checkpoint/100kcap; static/currentPG/review/nativeUNRUN/Rootonly. |')
text = '\n'.join(lines) + '\n'
summary = '- قياس تكلفة ENTRY المحدود أثبت تكرار فحص تعريفات المخططات في أول٣٫١٧٥ثانية؛ لم يصل للقرار ولا يمثل اختبارًا ناجحًا. E11 يستلم نفس فرع التشخيص لقياس أنواع المخططات الفعلية دون تعديل المنتج أو نسخ القيم؛ الفحص الفعلي التالي عند Root.\n'
text = text.replace('## ملخص للمستخدم (Arabic summary for the user)\n', '## ملخص للمستخدم (Arabic summary for the user)\n\n' + summary, 1)
assert hf.read_bytes() == before
hf.write_text(text, encoding='utf-8', newline='\n')
print(sha)
