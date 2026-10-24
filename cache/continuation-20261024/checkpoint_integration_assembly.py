from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-phase4-integration'
block = '''
- 2026-10-24, Codex01a16a93 / win-naji: FOUR published taskbranches now assembled in
  codex/phase4-integration at6b6c829cb (ordinary merges, allparents preserved), main untouched.
  KR1bf045 +MV8335df +KR5ec8d8 +H1/H2856dc retained; canonical sharedsource9e0a31 retained.
  Docs additive conflicts preserved; newer1007Linux summary wins over obsolete pending summary.
  cost_to_open automatically retained KR1refusals/doc and delegates to H2rawopening_cost with
  ONE outer_up. Read-only ASTpreflight receipt integration-preflight.json, one confirmed NEW
  refusal-boundary finding: generic non-Binance model-budget fallback admits Kraken despite
  missing approved cost row. Not evidence of full Kraken entry approval; KR12 remains open.
  Root owns git/HANDOFF/costkernel native probes. kr4_review exclusively owns integration
  risk_book.py/risk_verify.py +test_cash_pool_cost.py/test_cash_verifier_cost.py to whitelist
  ONLY existing Bybit/OKX model-budget rows, explicit unsupportedcost refusal; genuine failing
  negatives before repair. handoff_audit independently checks merged AST/pins and finaldiff.
  mv14c_review checks old known gate debts/current source without reruns and monitors existing
  thorough. NEXT close newrefusal +affectednativeprobes, draft combinedPR, then ONE coherent
  unchangedfullgate. Do not restart oldwholejobs or reimplement completed branches.
  Current taskheads: KR1bf0451556, MV8335dfc5bc, KR5ec8d8b5f7, H1/H2856dc85d0.
  All3oldwholegates endedRED,54newleg observations/13distinctnodeIDs/sixcauses; originalraw kept.
  Shared49distinctLinuxPASS via48reused+onlyfailedprivateURL1PASS; not full49repeat.
  R14oldsource0525 ARM925PASS/sourceunchanged; originalthorough continues, phaseacceptance OPEN.
'''
for folder in (root, tree):
    path = folder / 'docs/HANDOFF.md'
    text = path.read_text(encoding='utf-8')
    assert 'FOUR published taskbranches now assembled in' not in text
    marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
    text = text.replace(marker, marker + block, 1)
    text = text.replace('  KR1/MV8/KR5 جارية على مصادر ثابتة وR14/ARM/thorough في الطابور دون إعادة تشغيل.',
                        '  KR1/MV8/KR5 انتهت بنتائج حمراء محفوظة؛ أُصلحت أسبابها المشتركة وجُمعت الفروع\n  للمراجعة. نجح ARM السابق في925 حالة، وفحص thorough الأصلي مستمر دون إعادة تشغيل.')
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if line.startswith('| Coherent phase4/venue integration review |'):
            lines[index] = '| Coherent phase4/venue integration review | win-naji; Codex01a16a93 ROOT, codex/phase4-integration | Assembled6b6c829cb from4published taskrefs; shared49LinuxPASS reused. One new unsupported-cost refusal fix under disjoint review, then focused probes and ONE combined full gate. Main user merge only. |'
        elif line.startswith('| P4 H1/H2 stopped hardening recovery |'):
            lines[index] = '| P4 H1/H2 stopped hardening recovery | win-naji; Codex01a16a93 ROOT, codex/p4-hardening-recovery PR8 | Published585source/856docs;755distinctWindows causal union,1007nativeLinuxPASS. Included in combined review6b6c829cb; full/integratedARM/phaseacceptance OPEN. |'
        elif line.startswith('| KR1 settlement/risk rows, scanner close-out |'):
            lines[index] = '| KR1 settlement/risk rows, scanner close-out | win-naji; Codex01a16a93, codex/kr1-risk-recovery PR7 | Publishedbf045testrepairs; financial336f unchanged, independent20/20mutants preserved. OriginalfullRED kept; included in coherent integration review, no oldgate rerun. |'
        elif line.startswith('| MV8 OKX public REST/codec, final review repair |'):
            lines[index] = '| MV8 OKX public REST/codec, final review repair | win-naji; Codex01a16a93, codex/mv8-public-read PR6 | Published335df exactconfigreuse, sourcec414 unchanged;139distinctOKXunion. OriginalfullRED kept; included in coherent integration review, no oldgate rerun. |'
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
message = root / '.cache/continuation-20261024/integration-checkpoint-message.txt'
message.write_text('docs: record preserved branch assembly and new integration refusal review\n', encoding='utf-8')
for folder, branch in ((root, 'claude/project-status-remaining-dd262f'), (tree, 'codex/phase4-integration')):
    def git(*args):
        return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=folder, text=True).strip()
    assert git('branch', '--show-current') == branch
    assert not git('diff', '--cached', '--name-only')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=folder, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=folder, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', branch], cwd=folder, check=True)
    print(branch, git('rev-parse', 'HEAD'))
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
text = memory.read_text(encoding='utf-8')
assert 'LATEST coherent review assembly6b6c829cb' not in text
text += '''

2026-10-24 LATEST coherent review assembly6b6c829cb: allfour published taskrefs preserved
by ordinary merges in .claude/worktrees/codex-phase4-integration, SAMEcache/memory, main untouched.
Taskheads KR1bf045/MV8335df/KR5ec8d8/H1H2856dc. All3oldwholegates RED/sourceunchanged,
54newleg observations/13distinctnodeIDs/sixcauses, raw kept. Shared49LinuxPASS via48valid
reused+failedprivateURL1rerun; config2row repair reusedbyteexact onMV8/KR5. No oldgate restart.
H1/H2native1007LinuxPASS; R14oldsource0525ARM925PASS, originalthorough stillrunning.
Only jointlychanged financialfunctioncost_to_open automatically keepsKR1refusals andH2rawkernel
withONEouterround. Read-only preflight found NEW unsupported Kraken model-budget fallback in
book2helpers+independentverifier; completeKrakenentry NOT demonstrated. kr4_review owns
book/verify+2cash testfiles for minimal explicitrefusal; handoff_audit independentlyreviews;
root owns git/HANDOFF/probes; mv14c_review auditsoldknown debts/monitors. NEXT fix+focusednative,
draftcombinedPR thenONEcoherent unchangedfullgate. Follow HANDOFFlatest; no completedcampaignredo.
'''
memory.write_text(text, encoding='utf-8', newline='\n')
