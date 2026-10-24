from pathlib import Path
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/continuation-20261024'
block = '''
- 2026-10-24, Codex01a16a93 / win-naji: CLAIM two disjoint unfinished items BEFORE edits,
  both review copies from publishedb154/source180 INSIDE originalCRYPTO, samecache/memory/sync.
  R14 property-domain completion: codex/r14-property-domains at .claude/worktrees/codex-r14-properties,
  kr4_review owns ONLY tests/unit/risk/test_engine_limit_properties.py (brakemonotonicity+P2least
  leverage) and test_engine_gate_properties.py (P3realaggregatequality), localgenerationhelpers.
  Approved native-domain proposal r14-thorough-domain-proposal.json: same brakeinterval.1..1 on
  1e-4grid/orderedpairs; same USD40..100 headroom on.001grid;6actuallyconsumedcriticalfactstates
  withdisjointhealthy/firstbad generation. No unusedseed/salt/sortduplicates, production/profile/
  limit changes or finitewaiver. Old100/61/120exhaustionproof and33completed10000properties kept.
  Runonly3changedproperties, recordactual10000perproperty; no repeated33campaign.
  H3 paused hardening recovery: codex/p4-h3-recovery at .claude/worktrees/codex-p4-h3,
  handoff_audit owns ONLY risk_evaluate.py/risk_verify.py +new test_hardening_gates.py. Reuse
  saved53479byteH3test exactly and archivedsourcepatch, notnewcampaign; static165parametercombos
  are NOT executionproof. Frozen actualassertionbaseline FIRST, isolateimport/fixtureINFRAas0;
  selectiveport heldspecage/future, independentheldunjudgedproxydepth, underlyingsessiongate.
  Preserve nativePUBLICrank, H1pending/recheck, H2exactcash, KR1account/settlement andscope contracts;
  no wholefileoverwrite. AMD8guard/PAPERcontrols needactualexistingtrace, no inventedcoverage.
  Rootsolegit/HANDOFF, crossindependentreviews afterstablesource; rootcanassigndisjointpeerreview.
  Current180fullgate14096/76400 remains immutable/RUNNING, ARM926GREEN; no newduplicatefullgate.
  NEXT mandatorysyncthenbuildersoperateonlyownedreviewcopy; focusedchecks/mutations/results,
  publishdraftswithpendingfullacceptanceexplicit. Main usermerge only; no phasecompletionclaim.
'''
rows = '''| R14 three finite property domains | win-naji; Codex01a16a93 ROOT / kr4_review; codex/r14-property-domains | CLAIMED before edits; exactly3strategies in2testfiles, no product/profile/limits. Meaningful domains, only3targeted10000 runs;33completed campaigns reused. |
| P4 H3 paused gate hardening recovery | win-naji; Codex01a16a93 ROOT / handoff_audit; codex/p4-h3-recovery | CLAIMED before edits; savedH3test/patch reused, actualbaselinefirst thenselective3fileport. PreservePUBLIC/nativeH1/H2/KR1. Static165combos notexecutionproof. |
'''
folders = [(root, 'claude/project-status-remaining-dd262f', False),
           (root / '.claude/worktrees/codex-r14-properties', 'codex/r14-property-domains', True),
           (root / '.claude/worktrees/codex-p4-h3', 'codex/p4-h3-recovery', True)]
message = cache / 'r14-h3-claim-message.txt'
message.write_text('docs: claim unfinished property domains and saved H3 recovery\n', encoding='utf-8')
result = []
for folder, branch, new in folders:
    path = folder / 'docs/HANDOFF.md'
    text = path.read_text(encoding='utf-8')
    assert 'CLAIM two disjoint unfinished items BEFORE edits' not in text
    marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
    board = '| Task | Machine | State |\n|---|---|---|\n'
    assert text.count(board) == 1
    text = text.replace(marker, marker + block, 1).replace(board, board + rows, 1)
    path.write_text(text, encoding='utf-8', newline='\n')
    def git(*args):
        return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=folder, text=True).strip()
    assert git('branch', '--show-current') == branch
    assert not git('diff', '--cached', '--name-only') and git('status', '--porcelain=v1') == 'M docs/HANDOFF.md'
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=folder, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=folder, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', *(['-u'] if new else []), 'origin', branch], cwd=folder, check=True)
    result.append({'branch': branch, 'head': git('rev-parse', 'HEAD')})
(cache / 'r14-h3-claims.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result))
