from pathlib import Path
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/continuation-20261024'
out = cache / 'gate-closure-180'
out.mkdir(exist_ok=True)
native = json.loads((cache / 'linux-archives/P4-INTEGRATED-COUNT/gate-P4-INTEGRATED-COUNT-result.json').read_text(encoding='utf-8'))
assert native['exit'] == 1 and native['source_unchanged']
block = '''
- 2026-10-24, Codex01a16a93 / win-naji: source180 whole gate TERMINAL RED, exec76400 closed.
  Both legs: 32819 PASS/131 FAIL/3 collection/115 SKIP. The exact old ledger accounts for
  5 failures+3 collection per leg; 126 new unique nodes produce252 leg findings, not252 defects.
  Raw result and log preserved unchanged under linux-archives/P4-INTEGRATED-COUNT; source1255
  pins unchanged, raw log8b799130ef363dd13e2ff20291a157cfa65430c37f4f980d327f83e90a7339cc.
  Causal audit:122 GLOSSARY-dependent nodes; current glossary ends at2.12/line1048, losing later
  sections in a prior merge. ROOT acknowledges this merge error and will restore the full
  preserved text while retaining KR1 and R14 additions. Other4 nodes: unlisted audited venue
  branch, two literal OKX host ownership checks, one complete record golden. No assumed fixes
  or acceptance; source180 RED remains RED. H3 native177 and R14three x10000 receipts stay valid
  within their own scopes; they are not a whole-phase result.

  CLAIM residual closure BEFORE edits on PR9/codex-phase4-integration:
  ROOT owns docs/GLOSSARY.md recovery and all Git/HANDOFF/memory.
  kr4_review owns ONLY tests/architecture/test_venue_static.py and
  tests/unit/ctl/test_market_scope.py after causal proposal/root release: narrowly register
  the approved function and exact native OKX host owner, retaining negative controls.
  handoff_audit owns ONLY tests/unit/risk/test_r10_record_golden.py after semantic JSON leaf
  proof/root release: compare all operands and decision fields, no blind golden regeneration.
  mv14c_review owns read-only full failure/provenance audit and independent recovery review.
  Cache h4 partial harness and catalogues are preserved; H4 mutant execution stays UNRELEASED.
  No new full gate, parser waiver, product/ledger/profile/limit or URL-grant change authorized.
  NEXT sync, confirm exact provenance/primary causes, focused repairs and failed-only Linux,
  then independent review and refreshed immutable H4 source. Final phase acceptance remains open.
'''
row = '| Integrated180 residual gate closure | win-naji; Codex01a16a93 ROOT / kr4_review / handoff_audit / mv14c_review; PR9 | CLAIMED:122 glossary-dependent +4 distinct residual nodes; disjoint four-file scopes. Preserve RED, diagnose then focused repairs; H4 execution held, no duplicate whole gate. |\n'
message = out / 'claim-message.txt'
message.write_text('docs: claim bounded residual integration failures before repair\n', encoding='utf-8')
result = []
for tree, branch in [(root, 'claude/project-status-remaining-dd262f'), (root / '.claude/worktrees/codex-phase4-integration', 'codex/phase4-integration')]:
    def git(*args):
        return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True).strip()
    assert git('branch', '--show-current') == branch and not git('status', '--porcelain=v1')
    path = tree / 'docs/HANDOFF.md'
    text = path.read_text(encoding='utf-8')
    assert 'CLAIM residual closure BEFORE edits' not in text
    marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
    board = '| Task | Machine | State |\n|---|---|---|\n'
    assert text.count(board) == 1
    text = text.replace(marker, marker + block, 1).replace(board, board + row, 1)
    arabic = '## ملخص للمستخدم (Arabic summary for the user)\n'
    text = text.replace(arabic, arabic + '\n- 2026-10-24، البوابة الشاملة للمصدر180 انتهت RED:126حالة جديدة متميزة،122منها ناتجة عن فقد جزء من القاموس في دمج سابق. استعادة النص وأربع حالات أخرى قيد المعالجة؛ نتائج H3 وخصائص PR11 المركزة تبقى محفوظة، وH4 لم يبدأ التنفيذ بعد.\n', 1)
    path.write_text(text, encoding='utf-8', newline='\n')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=tree, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=tree, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', branch], cwd=tree, check=True)
    result.append({'branch': branch, 'head': git('rev-parse', 'HEAD')})
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
text = memory.read_text(encoding='utf-8')
assert 'LATEST source180 TERMINAL RED126newunique' not in text
memory.write_text(text + '''

2026-10-24 LATEST source180 TERMINAL RED126newunique/252legfindings, exec76400closed.
Each leg32819P131F3collect115skip; exact oldledger5F3collect.122glossarydependent nodes from
truncated docs/GLOSSARY.md (ends2.12), plus VEN1 registration1/OKXscope2/R10recordgolden1.
ROOT acknowledges prior merge error; recover preserved full glossary plus all new additions.
Residual closure claimed on PR9 before edits: root glossary/Git; kr4 two architecture/scope
tests; handoff one recordgolden test after semanticproof; mv14 independent causal audit.
No product/ledger/profile/grant relaxation. H4 catalogues/harness partial saved, execution
UNRELEASED until baseline causes closed and source refreshed. H3 native177/R14three10000
proofs remain bounded; main unchanged. NEXT sync claim, narrow causal fixes/failed-only
Linux and independent review, preserve all raw RED. No full gate currently running.
''', encoding='utf-8', newline='\n')
roadmap = root / '.cache/ROADMAP.md'
text = roadmap.read_text(encoding='utf-8')
old = '  نجحت75حالة Linux المتأثرة ثم ARM الحالي926حالة؛ البوابة الشاملة للمصدر المصحح جارية.'
new = '  نجحت75حالة Linux المتأثرة ثم ARM الحالي926حالة؛ البوابة الشاملة انتهت RED في126حالة جديدة متميزة.\n  منها122تابعة لقاموس بُتر في دمج سابق، وأربع حالات أخرى؛ الإصلاح المحدد محجوز قبل تشغيل H4.'
assert text.count(old) == 1
roadmap.write_text(text.replace(old, new, 1), encoding='utf-8', newline='\n')
(out / 'claim-checkpoint.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result), flush=True)
