from pathlib import Path
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/continuation-20261024'
block = '''
- 2026-10-24, Codex01a16a93 / win-naji: PHASE4 NOT COMPLETE; PRIORITY IS FORMAL PHASE4 CLOSURE.
  User explicitly: "خلص كل شئ باقي ومتبقي بالرابعه الى اقفاله بشكل رسمي". Defer further
  Phase5 work. Existing P5-E0 guardrail-only two-file draft is preserved in Git on its review
  branch (53 Windows focused passes, Ruff cleanup incomplete; no Linux/full E0 acceptance).
  All302 accepted H4 payloads stay closed and are not rerun. R11-57-CEF exec14043/PID32400
  TERMINAL EXIT3:54 strict candidates+3 raw rejected call failures(C2-M11/M13/M18), exact
  source/private restore; independent raw review pending, not yet added to302. R0-R8 strict
  independent reviewaef68754 releases169 unexecuted original edits; original32 holds remain,
  five additional genuine semantic call exceptions await a row-specific review. H4's plan
  names failing tests; AssertionError-only is a cached driver rule, not a product constraint.
  No blanket exception acceptance or producer/test rewrite to satisfy driver wording.
  R11 source review: v4a first100 original67-166 frozen76eligible/24held; v4b167-266 in progress.
  Next disjoint v5a267-366 and v5b367-467 finish original source review, with all raw/native
  semantics, composite payload and missing-selector debts preserved. Static READY is not a kill.
  NEXT execute unexecuted eligible packs, review actual failures, resolve all original H4
  obligations, then required final V/ARM/thorough/scope and outstanding phase exit handoffs.
  Official phase acceptance requires its actual gate, not counts or a draftPR title. PR4..12
  are still unmerged; no automatic main merge or LIVE action is authorized by this priority.
'''
decision = '''

## 2026-10-24 — Finish every remaining Phase4 obligation before continuing Phase5

- User: «خلص كل شئ باقي ومتبقي بالرابعه الى اقفاله بشكل رسمي».
- Priority is full Phase4 completion and formal gate closure. Preserve the unfinished Phase5
  guardrail preparation, then concentrate parallel work on the remaining Phase4 obligations.
- This does not mark partial mutation evidence or draft PRs as phase acceptance, waive a gate,
  request another routine permission pause, or change the existing user-merge rule for main.
'''
message = cache / 'phase4-only-message.txt'
message.write_text('docs: prioritize complete Phase4 closure and preserve deferred guardrail work\n', encoding='utf-8')
states = []
trees = [(root, 'claude/project-status-remaining-dd262f'),
         (root / '.claude/worktrees/codex-phase4-integration', 'codex/phase4-integration'),
         (root / '.claude/worktrees/codex-p5-e0-guardrails', 'codex/p5-e0-guardrails')]
for tree, branch in trees:
    def git(*args):
        return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True).strip()
    assert git('branch', '--show-current') == branch
    if branch.endswith('guardrails'):
        assert set(git('ls-files', '--others', '--exclude-standard').splitlines()) == {
            'tests/architecture/rules/exec_static.py', 'tests/architecture/test_exec_static.py'}
        assert not git('diff', '--name-only')
    else:
        assert not git('status', '--porcelain=v1')
    path = tree / 'docs/HANDOFF.md'
    text = path.read_text(encoding='utf-8')
    assert 'PRIORITY IS FORMAL PHASE4 CLOSURE' not in text
    marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
    text = text.replace(marker, marker + block, 1)
    old = next(line for line in text.splitlines() if line.startswith('| P5 E0 independent guardrail preparation |'))
    text = text.replace(old, '| P5 E0 independent guardrail preparation | win-naji; Codex01a16a93 ROOT; codex/p5-e0-guardrails | DEFERRED by latest Phase4 priority. Two-file guardrail-only WIP preserved,53 Windows focusedPASS; Ruff cleanup/full E0/Linux acceptance unfinished. No product code/grant/phase acceptance. |', 1)
    arabic_heading = '## ملخص للمستخدم (Arabic summary for the user)\n'
    text = text.replace(arabic_heading, arabic_heading + '\n- 2026-10-24، المرحلة الرابعة غير مكتملة وغير معتمدة رسميًا.أولوية المستخدم إغلاق كل متبقياتها وبواباتها؛تحضير الخامسة محفوظ ومؤجل.الـ302 دليل تحوير محدد وليست قبول مرحلة،والـPRs المفتوحة لم تُدمج.\n', 1)
    path.write_text(text, encoding='utf-8', newline='\n')
    answers = tree / 'docs/spec/readme-answers.md'
    original = answers.read_bytes()
    assert len(original) > 100_000 and b'Finish every remaining Phase4 obligation before continuing Phase5' not in original
    answers.write_bytes(original + decision.encode('utf-8'))
    files = ['docs/HANDOFF.md', 'docs/spec/readme-answers.md']
    if branch.endswith('guardrails'):
        files.extend(['tests/architecture/rules/exec_static.py', 'tests/architecture/test_exec_static.py'])
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', *files], cwd=tree, check=True)
    assert set(git('diff', '--cached', '--name-only').splitlines()) == set(files)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=tree, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', '--set-upstream', 'origin', branch], cwd=tree, check=True)
    states.append({'branch': branch, 'head': git('rev-parse', 'HEAD')})
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
text = memory.read_text(encoding='utf-8')
memory.write_text(text + '\n\n2026-10-24 latest user priority: finish ALL remaining Phase4 until formal closure.\nPhase4 remains NOT COMPLETE, draftPRs are not acceptance. P5 two-file guardrail preparation\nis preserved on codex/p5-e0-guardrails,53WindowsPASS/Ruffcleanup pending/noLinuxacceptance;\ndefer moreP5work. Closed302 remains exact root table; newR11-57run terminal54candidates+3rejected\nC2M11/M13/M18 with fullrestore, independentreview pending. R0R8 strict169 unexecuted source review\naef68754;5semantic-call exception reviews and32original holds. R11 v4a100source76eligible24held,\nv4bnext100 then v5a267-366/v5b367-467 finish original review; staticeligible notfreshkill.\nNo routine permissionhandover, no originaltestrewrite/productguard relaxation for driverpolicy.\nNext close actualH4obligations then finalV/ARM/thorough/scope/exit handoffs; main usermerge only.\n', encoding='utf-8', newline='\n')
(cache / 'phase4-only-checkpoints.json').write_text(json.dumps(states, indent=2) + '\n', encoding='utf-8')
print(json.dumps(states), flush=True)
