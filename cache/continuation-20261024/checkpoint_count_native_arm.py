from pathlib import Path
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-phase4-integration'
cache = root / '.cache/continuation-20261024'
out = cache / 'linux-archives/P4-INTEGRATED-COUNT'
native = json.loads((out / 'COUNT-PINS-FAILED-ONLY/result.json').read_text(encoding='utf-8'))
process = json.loads((out / 'arm64-P4-INTEGRATED-COUNT-ARM-process.json').read_text(encoding='utf-8'))
assert native['exit'] == 0 and native['source_unchanged'] and native['head'] == process['head']
assert native['head'] == '180f343dbf50cae8c6415616fb59f71cc9b9ab42'
block = f'''
- 2026-10-24, Codex01a16a93 / win-naji: count pin repair180f343dbf50cae8c6415616fb59f71cc9b9ab42
  native x64 GREEN75PASS/0fail/skip in17.39s, ONLY75originalfailedcases selected;1255pinsunchanged.
  Archive P4-INTEGRATED-COUNT ZIP018e6d4108d88b8b779af39d991ad35bc6676725533c3c3b6b25df6f0d5a7e4d.
  IndependentfinalASTreview CLOSED; sourcechange is one testfile, all316productionfiles unchanged.
  Count3/limit6/headroom3literaloracle+10dependenthashpins, original6input/policy/derivedpins kept.
  Current requiredARM RUNNING PID{process['pid']}/exec91135, label P4-INTEGRATED-COUNT-ARM on SAME
  immutable180source. Read process/resultJSON inarchive, do NOT rerun75 or duplicateARM.
  Fullgate intentionallynotlaunched until currentARMgreen; old1fwhole explicitlycancelled with
  exactPID/container/sourceproof and allrawRED preserved. P5native10000 proof reused unchanged.
  OldR14thorough22320 continues unchanged. KR6 foundationa559claimed, new2modules/tests under
  kr4_review, handoff_audit independentreview; no otherfinancialfiles/otherassistant scopes touched.
  NEXT await currentARM +oldthorough terminalreceipts; completeKR6focused/casualreview inparallel;
  only then ONE authoritativefullgate on correctedsource. Fullphaseacceptance OPEN, main usermerge.
'''
for folder in (root, tree):
    path = folder / 'docs/HANDOFF.md'
    text = path.read_text(encoding='utf-8')
    assert 'native x64 GREEN75PASS/0fail/skip in17.39s' not in text
    marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
    text = text.replace(marker, marker + block, 1)
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if line.startswith('| Coherent phase4/venue integration review |'):
            lines[index] = '| Coherent phase4/venue integration review | win-naji; Codex01a16a93 ROOT, codex/phase4-integration PR9 | Source180f343/1255 frozen, justifiedpinfix independentlyclosed,75failed-only nativeLinuxPASS,316productionfilesunchanged. RequiredARM41096/91135 RUNNING; no fullgateuntilgreen. Old1fRED/cancel/raw kept. |'
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
message = cache / 'count-native-arm-message.txt'
message.write_text('docs: preserve failed-only native closure and corrected source ARM run\n', encoding='utf-8')
for folder, branch in ((root, 'claude/project-status-remaining-dd262f'), (tree, 'codex/phase4-integration')):
    def git(*args):
        return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=folder, text=True).strip()
    assert git('branch', '--show-current') == branch
    assert not git('diff', '--cached', '--name-only')
    assert git('status', '--porcelain=v1') == 'M docs/HANDOFF.md'
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=folder, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=folder, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', branch], cwd=folder, check=True)
    print(branch, git('rev-parse', 'HEAD'))
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
text = memory.read_text(encoding='utf-8')
assert 'LATEST correctedsource180f343' not in text
text += f'''

2026-10-24 LATEST correctedsource180f343 onlytestdeterminism changes,316produnchanged; nativefailed-only
75PASS17.39s/0fail/skip/1255pinsunchanged. No75rerun. P4-INTEGRATED-COUNT immutablearchive; required
ARM PID{process['pid']}/exec91135 labelP4-INTEGRATED-COUNT-ARM RUNNING, nofullgateuntilthisgreen.
IndependentfinalASTreview closed, exactly10reviewedoutputhashpins+literalcount3/limit6/headroom3,
all6input/policy/derivedpins kept. Original1fARMRED851/75, x64firstFAILsamehash, wholecancelledexactly
34204/A-Bids/source withrawkept/0acceptance. P5native10000proofreusedunchanged; oldR14thorough22320
stillrunning/readterminalJSON beforeanything. KR6foundationa559claimed/synced,new2publicmodules/tests
kr4owner, handoff_auditreadonlyreview, noauth/network/runtimeadoption. NEXT ARM+oldthoroughresults,
finishnewKR6boundedproof, ONEcorrectedsourcefullgate; followHANDOFF latest. No mainmerge/phaseapproval.
'''
memory.write_text(text, encoding='utf-8', newline='\n')
