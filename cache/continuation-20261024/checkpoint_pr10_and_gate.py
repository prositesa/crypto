from pathlib import Path
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/continuation-20261024'
native = json.loads((cache / 'linux-archives/KR6-FOUNDATION/result.json').read_text(encoding='utf-8'))
arm = json.loads((cache / 'linux-archives/P4-INTEGRATED-COUNT/arm64-P4-INTEGRATED-COUNT-ARM-result.json').read_text(encoding='utf-8'))
gate = json.loads((cache / 'linux-archives/P4-INTEGRATED-COUNT/gate-P4-INTEGRATED-COUNT-process.json').read_text(encoding='utf-8'))
assert native['exit'] == 0 and native['unchanged'] and arm['exit'] == 0 and arm['source_unchanged']
assert gate['head'] == arm['head'] == '180f343dbf50cae8c6415616fb59f71cc9b9ab42'
block = f'''
- 2026-10-24, Codex01a16a93 / win-naji: PR10 OPEN/DRAFT/unmerged, native KR6 foundation GREEN:
  https://github.com/prositesa/crypto/pull/10, source5ad6572d25bff3a2b1d291dba1576bd8de5194b7,
  linux-archives/KR6-FOUNDATION,117PASS/0fail/skip,1267pinsunchanged. Two new offlinepublicmodules,
  117distinctWindows union/static5PASS, K6-5actualbehavioralkill/restoredGREEN, independentsemantic
  andcommittedbytepreservation reviews CLOSED.5fixtures12309bytes match original+working+Git,
  narrow5named-text exceptions preserveCRLF. Ordinarymerge61 importedreviewed180countpins;
  allKR6code/testpins unchanged. FullKR6clients/parsers/config/runtime/prerequisitegates/ARM OPEN.
  Integrated180 requiredARM terminalGREEN926PASS/0fail/skip,1255pinsunchanged, no moreARM rerun.
  ONEcorrectedsource authoritativefullgate RUNNING PID{gate['pid']}/exec76400, P4-INTEGRATED-COUNT;
  readterminalJSONbeforeanyrun, keep immutablearchive. Earlier1fRED/cancel remains boundedhistory.
  OriginalR14thorough terminalnative64PASS/0fail/skip on0525/1185pinsunchanged; rawstats33properties
  have10000passing each,3finite exhaust at100/61/120 withnothing-left-to-do. PLAN1239-1241 requires
  10000PERproperty; thatcriterion staysOPENfor3, nofiniteexception/relaxedcounts/repeatedcampaign.
  Originalempty-array parserresult retained; offlineaudit, not freshpytest. CurrentP5separately
  proved10000on1f, reusedwithunchangedmath/testpins. kr4_review onlyreadonlyproposesmeaningful
  finite-domainexpansion, handoff_audit onlyreadonlyinventoriessavedH3; no sourceeditingclaims yet.
  NEXT finish currentfullgate byreceipt; resolveonlynewfailures. Keep3finitecriterion/SI1adoption/
  H3-H4-verifier/production3facts/rawcapture debts explicit. main usermerge only, phaseNOTaccepted.
'''
folders = [(root, 'claude/project-status-remaining-dd262f'),
           (root / '.claude/worktrees/codex-phase4-integration', 'codex/phase4-integration'),
           (root / '.claude/worktrees/codex-kr6-public-foundation', 'codex/kr6-public-foundation')]
message = cache / 'pr10-gate-checkpoint-message.txt'
message.write_text('docs: publish Kraken native proof and corrected source gate status\n', encoding='utf-8')
for folder, branch in folders:
    path = folder / 'docs/HANDOFF.md'
    text = path.read_text(encoding='utf-8')
    assert 'PR10 OPEN/DRAFT/unmerged, native KR6 foundation GREEN' not in text
    marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
    text = text.replace(marker, marker + block, 1)
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if line.startswith('| Coherent phase4/venue integration review |'):
            lines[index] = '| Coherent phase4/venue integration review | win-naji; Codex01a16a93 ROOT, codex/phase4-integration PR9 | Source180f343/1255 immutable,75failed-only nativePASS,ARM926GREEN. ONEfullgate14096/76400 RUNNING; readP4-INTEGRATED-COUNT result beforeanyrun. Phaseexit/finite3criterion stillOPEN, mainusermerge. |'
        elif line.startswith('| KR6 public-read foundation, offline preparation |'):
            lines[index] = '| KR6 public-read foundation, offline preparation | win-naji; Codex01a16a93 ROOT / kr4_review; codex/kr6-public-foundation PR10 | Published5ad6572;117Windows+117Linux same117unique cases,static5PASS,1causalmutantkill,independentreviewsCLOSED,5Gitfixturesbyteexact. FullKR6/runtime/dependencies/ARM pending; no duplicatefullgate. |'
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
    def git(*args):
        return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=folder, text=True).strip()
    assert git('branch', '--show-current') == branch
    assert not git('diff', '--cached', '--name-only') and git('status', '--porcelain=v1') == 'M docs/HANDOFF.md'
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=folder, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=folder, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', branch], cwd=folder, check=True)
    print(branch, git('rev-parse', 'HEAD'))
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
text = memory.read_text(encoding='utf-8')
assert 'LATEST PR10native117' not in text
text += f'''

2026-10-24 LATEST PR10native117/0fail/skip on5ad6572/1267unchangedpins;117WindowssameIDs,static5,
K6-5actualkill/restoredGREEN, independentsemantic+GitbytepreservationCLOSED. Ordinarymerge61keeps
corrected180pins;5fixtures12309BexactincludingCRLF via5local-text rules. FullKR6runtime/config/
prerequisites/clients/ARM stillOPEN; PR10DRAFT https://github.com/prositesa/crypto/pull/10.
Integrated180ARM926GREEN/sourceunchanged, noARMrepeat. ONEfullgate PID{gate['pid']}/exec76400 at
P4-INTEGRATED-COUNT RUNNING, readresultJSON; neverduplicate. Old1fARMRED/canceledwhole preserved.
OriginalR14thorough native64PASS/0525unchanged,33properties10000each plus3finiteexhaust100/61/120.
LiteralPLAN1239-1241criterion remainsOPENfor3; noexception/relaxation/repeatedcampaign. Parserempty
arrays preserved, offlineauditonly. kr4readonlyproposesmeaningfuldomains, handoffreadonlyH3saved
inventory; no newtest/codeclaim. NEXT currentfullgate terminal, targetednewfailureonly, then
claim genuineunfinishedH3/finitepropertywork asappropriate. PhaseNOTaccepted/mainusermerge only.
'''
memory.write_text(text, encoding='utf-8', newline='\n')
