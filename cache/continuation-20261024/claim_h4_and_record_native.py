from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/continuation-20261024'
r14 = json.loads((cache / 'linux-archives/R14-PROPERTY-DOMAINS/thorough3-result.json').read_text(encoding='utf-8'))
h3 = json.loads((cache / 'linux-archives/P4-H3-RECOVERY/P4-H3-NATIVE177/result.json').read_text(encoding='utf-8'))
assert r14['exit'] == 0 and r14['counts_proven_10000_each'] and r14['source_unchanged']
assert h3['exit'] == 0 and h3['source_unchanged']
block = '''
- 2026-10-24, Codex01a16a93 / win-naji: PR11 and PR12 focused deliveries are published,
  independently reviewed and native Linux GREEN. PR11: source ceee55, ONLY three changed
  properties each generated 10,000 PASS/0 FAIL/0 invalid; 623.74s, all1255 pins unchanged.
  Independent offline statistics audit closed; original33 campaigns/P5 not rerun. These are
  bounded receipts, not a claim that prior-source thorough evidence meets final V on a new tree.
  PR12: source eddc7c586, full new H3 file 177 PASS/0 FAIL/0 SKIP in9.36s; all1256 pins unchanged.
  Windows union177, seven assertion-killed causal controls restored; earlier survivor preserved.
  D17 and both independent reviews closed. Evidence is in continuation-20261024/{h3-recovery,
  r14-property-domains,linux-archives/P4-H3-RECOVERY,linux-archives/R14-PROPERTY-DOMAINS}.
  Ordinary merges 3b60cad25 then ac82406c7 assemble both in PR9, preserving all five source/test
  pins and both histories. Only two HANDOFF conflicts; no code conflicts. Main remains unchanged.

  CLAIM H4 before implementation: ROOT and subagents below, same codex/phase4-integration
  review tree, same canonical cache/memory. ROOT alone changes Git/HANDOFF/product files.
  mv14c_review owns cache h4-execution/harness: strict offline native Linux batch driver from
  accepted R9/R10 ContainerSpec/network=False/leg_command pattern; root reviews before execution.
  handoff_audit owns cache h4-execution/packs/r0-r8: map exact retained R0-R8 mutation inputs to
  assembled source, preserve original tables, identify selectors and obsolete semantics honestly.
  kr4_review owns cache h4-execution/packs/own20: at least20 genuinely new risk-critical candidates;
  no relabeling the seven H3 or KR1 second-campaign mutations as H4 new credit.
  ROOT coordinates R9/R10/R11/R13/MV/KR mappings and native pack releases. All packs use isolated
  immutable-source execution copies and disjoint cache paths; no concurrent product file edits.
  Preparation is allowed after sync, but NO mutant execution until root freezes the assembled
  archive and reviews the harness/selection. Baseline and fresh-process module/scanner origins,
  actual intended assertion failure, zero collection/import/fixture-error credit, full restore
  hashes are mandatory. Reuse baseline per identical selector set; never reuse old kills as fresh.
  Keep existing6 slots and7200 bounds; split packs instead of relaxing profiles/limits/ledger.
  The fresh H4 replay and >=20 new controls are explicit PLAN1432-1436 obligations, not rebuilds.
  Source180 whole gate14096/exec76400 continues separately on its frozen archive (last native
  sample A66%/B67%, no terminal verdict); ARM926 GREEN retained. No duplicate whole gate started.
  NEXT sync claim, freeze assembled source, review strict driver, then release bounded H4 packs.
  Final H4/full V gates, SI1 adoption, three production facts and phase acceptance remain open.
'''
row = '| P4 H4 final mutation campaign | win-naji; Codex01a16a93 ROOT / handoff_audit / kr4_review / mv14c_review; PR9 | CLAIMED before implementation: disjoint cache harness/R0-R8/new20 preparation; root freeze+review before any native mutant. Strict assertion kills/restore, old evidence preserved, no product overlap or duplicate whole gate. |\n'
message = cache / 'h4-inventory/claim-message.txt'
message.write_text('docs: publish H3 and property proofs and claim final mutation work\n', encoding='utf-8')
result = []
folders = [(root, 'claude/project-status-remaining-dd262f'),
           (root / '.claude/worktrees/codex-phase4-integration', 'codex/phase4-integration'),
           (root / '.claude/worktrees/codex-p4-h3', 'codex/p4-h3-recovery'),
           (root / '.claude/worktrees/codex-r14-properties', 'codex/r14-property-domains')]
for tree, branch in folders:
    def git(*args):
        return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True).strip()
    assert git('branch', '--show-current') == branch and not git('status', '--porcelain=v1')
    path = tree / 'docs/HANDOFF.md'
    text = path.read_text(encoding='utf-8')
    assert 'CLAIM H4 before implementation' not in text
    marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
    board = '| Task | Machine | State |\n|---|---|---|\n'
    assert text.count(board) == 1
    text = text.replace(marker, marker + block, 1).replace(board, board + row, 1)
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if line.startswith('| R14 three finite property domains |'):
            lines[index] = '| R14 three finite property domains | win-naji; Codex01a16a93 ROOT / kr4_review; PR11 | Focused delivery GREEN: exact3x10000 native PASS, all1255 pins unchanged, static and independent reviews closed. Old33/P5 retained; final phase V remains open. |'
        elif line.startswith('| P4 H3 paused gate hardening recovery |'):
            lines[index] = '| P4 H3 paused gate hardening recovery | win-naji; Codex01a16a93 ROOT / handoff_audit; PR12 | Focused delivery GREEN: 177 native PASS, unchanged1256 pins; Windows causal union177, D17 fixed, seven causal kills restored and two reviews closed. H4/final acceptance pending. |'
        elif line.startswith('| Coherent phase4/venue integration review |'):
            lines[index] = '| Coherent phase4/venue integration review | win-naji; Codex01a16a93 ROOT; PR9 | Reviewed H3+R14 assembled ac82406c7, five file pins preserved. New H4 claim prepares immutable campaign; older180 whole gate14096/76400 still running separately, ARM926 GREEN bounded. Main user merge only. |'
    text = '\n'.join(lines) + '\n'
    # Keep the user-facing summary current without rewriting its older history.
    arabic_marker = '## ملخص للمستخدم (Arabic summary for the user)\n'
    assert text.count(arabic_marker) == 1
    text = text.replace(arabic_marker, arabic_marker + '\n- 2026-10-24، أحدث نتيجة: العمل في المرحلة4 وتوسعات المنصات. نجحت خصائص PR11 الثلاث في10000حالة لكل واحدة على Linux، وH3 في PR12 نجح في177حالة وأُغلقت مراجعتاه. جُمعت التصحيحات في PR9؛ H4 محجوز للتنفيذ التالي، والبوابة الشاملة السابقة ما زالت جارية. لا اعتماد كامل للمرحلة ولا دمج في main.\n', 1)
    path.write_text(text, encoding='utf-8', newline='\n')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=tree, check=True)
    assert git('diff', '--cached', '--name-only') == 'docs/HANDOFF.md'
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=tree, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', branch], cwd=tree, check=True)
    result.append({'branch': branch, 'head': git('rev-parse', 'HEAD')})
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
text = memory.read_text(encoding='utf-8')
assert 'LATEST H3+R14 GREEN, H4 CLAIMED' not in text
memory.write_text(text + '''

2026-10-24 LATEST H3+R14 GREEN, H4 CLAIMED: PR11 native three changed properties each10,000
passing/0failing/0invalid, ceee55/1255 unchanged pins; independent offline audit closed.
PR12 H3 native177 PASS/0fail/skip in9.36s, eddc7c586/1256 unchanged pins; Windows causal union177,
seven assertion kills restored, old survivor retained, D17 and both reviews closed. PR9 ordinary
merges3b60cad25/ac82406c7 preserve five pins and histories; no code conflicts, main unchanged.
H4 root+three subagents claimed in HANDOFF before implementation: mv14 strict Linux batch
harness, handoff R0-R8 mapping, kr4 >=20NEW candidates, root other packs/Git/product edits.
Disjoint canonical cache h4-execution; sync then freeze assembled source and root-review driver
BEFORE any mutant execution. Existing accepted offline ContainerSpec/network=False/leg_command
batch pattern avoids repeated source/install work, with fresh processes and exact restore.
No import/collection/fixture faults counted as kills, old results not fresh H4 credit.
Source180 whole gate14096/76400 still separate (last66%/67%), ARM926 boundedGREEN. Read its
terminal receipt before any new whole gate. Final H4/V/SI1/three production facts remain open.
''', encoding='utf-8', newline='\n')
roadmap = root / '.cache/ROADMAP.md'
text = roadmap.read_text(encoding='utf-8')
old = '- PR4..10 غير مدمجة؛ دمج main للمستخدم، واعتماد المرحلة4 الكامل ما زال مفتوحًا.'
assert text.count(old) == 1
new = '''- PR11 أغلق نقص نطاق الخصائص الثلاث:10000نجاح لكل واحدة على Linux بلا إخفاق أو حالات غير صالحة؛
  الفحوص الـ33 السابقة وP5 محفوظة دون إعادة. قبول V على الشجرة النهائية يظل شرطًا مستقلًا.
- PR12 استكمل H3 المحفوظ:177نجاحًا على Linux، وإصلاح الجلسة مثبت بحدود عددية مستقلة؛
  أُغلقت المراجعتان والتحويرات السبعة السببية، مع حفظ الناجي السابق قبل تقوية اختباره.
- جُمعت PR11/12 في فرع التكامل PR9 دون تغيير بصمات ملفاتها. H4 محجوز الآن: إعادة التحويرات
  التي تنص عليها الخطة وإضافة20جديدة على الأقل، ضمن حزم Linux معزولة واستعادة دقيقة.
- PR4..12 غير مدمجة؛ دمج main للمستخدم، واعتماد المرحلة4 الكامل ما زال مفتوحًا.'''
roadmap.write_text(text.replace(old, new, 1), encoding='utf-8', newline='\n')
(cache / 'h4-inventory/claim-checkpoint.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result), flush=True)
