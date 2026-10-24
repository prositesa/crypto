from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-phase4-integration'
cache = root / '.cache/continuation-20261024'
out = cache / 'linux-archives/P4-INTEGRATED'
manifest = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
assert manifest['head'] == '1f9706a7666978f5f98541f7e7b81dfb96670860' and len(manifest['files']) == 1255
native = json.loads((out / 'INTEGRATION-REFUSAL/result.json').read_text(encoding='utf-8'))
assert native['exit'] == 0 and native['source_unchanged']
review = json.loads((cache / 'integration-refusal/independent-review.json').read_text(encoding='utf-8'))
assert review['status'] == 'INDEPENDENT_REFUSAL_DIFF_REVIEW_CLOSED'
processes = {}
for key, name in [('gate', 'gate-P4-INTEGRATED-process.json'), ('arm64', 'arm64-P4-INTEGRATED-ARM-process.json'), ('p5', 'thorough-P5-process.json')]:
    processes[key] = json.loads((out / name).read_text(encoding='utf-8'))
    assert processes[key]['head'] == manifest['head']
record = {'head': manifest['head'], 'files': len(manifest['files']), 'archive_sha256': manifest['archive_sha256'], 'native7': native, 'processes': processes, 'main_merged': False}
(cache / 'integrated-running-checkpoint.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
block = f'''
- 2026-10-24, Codex01a16a93 / win-naji: coherent source1f9706a7666978f5f98541f7e7b81dfb96670860
  FROZEN1255trackedpins, ZIP01c0412a73d5fdaff669f081d70bce84a08041c61519d48f564c682068952fcb,
  linux-archives/P4-INTEGRATED. NativeLinux7PASS/0fail/skip,1255pinsunchanged; refusaldiff
  independentlyCLOSED/noissues. Premerge/mergedcost11pass retained with exactmathASTreuse,
  source585H1/H2Linux1007 remains bounded priorproof, no duplicate fullcohort.
  ONE unchanged authoritative combinedgate RUNNING PID{processes['gate']['pid']}/exec95644;
  currentARM RUNNING PID{processes['arm64']['pid']}/exec73517;
  changedP5-onlythorough10000 RUNNING PID{processes['p5']['pid']}/exec42632.
  Allread SAMEimmutablearchive; originaloldR14thorough22320/exec80035 continues separately.
  Bounds remain6slots/PYTEST7200/TOOLS2400/ARM5400/WAIT7200, no policylimit/ledger changes.
  Exactlogs/process/resultJSON inP4-INTEGRATED; pollreceipts, NEVER restart duplicatejobs.
  OriginalR14ARM925green is old0525scope, not thissourceapproval; currentARM separatelyrequired.
  PR9 https://github.com/prositesa/crypto/pull/9 isOPEN/DRAFT/unmerged, mergeable as lastread;
  main still75694d7e1801739da4106ffcf650bfe82ecd5b26. Rootgit/HANDOFF, mv14c_review monitors;
  idle reviewers onlyread-only plan/evidence audits. NEXT inspect terminalJSON +rawstats,
  preserveallRED/INFRA; anyfinding gets failed/affectedrepaironly. Fullphaseacceptance OPEN.
'''
for folder in (root, tree):
    path = folder / 'docs/HANDOFF.md'
    text = path.read_text(encoding='utf-8')
    assert 'ONE unchanged authoritative combinedgate RUNNING PID' not in text
    marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
    text = text.replace(marker, marker + block, 1)
    text = text.replace('  للمراجعة. نجح ARM السابق في925 حالة، وفحص thorough الأصلي مستمر دون إعادة تشغيل.',
                        '  للمراجعة في PR9؛ نجح إصلاح التكامل على Linux. البوابة الشاملة المجمعة وARM\n  وفحص الخاصية المعدلة جارية مرة واحدة؛ فحص thorough الأصلي مستمر دون إعادة تشغيل.')
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if line.startswith('| Coherent phase4/venue integration review |'):
            lines[index] = '| Coherent phase4/venue integration review | win-naji; Codex01a16a93 ROOT, codex/phase4-integration PR9 | Source1f9706/1255pins frozen; newrefusal independentlyclosed,7LinuxPASS+11mathPASS reused. ONEcombinedgate95644/currentARM73517/changedP5thorough42632 RUNNING. ReadP4-INTEGRATED receipts before anyrun; main usermerge only. |'
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
message = cache / 'integrated-jobs-message.txt'
message.write_text('docs: pin one combined gate and current source ARM checks\n', encoding='utf-8')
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
assert 'LATEST source1f9706a76 immutable1255pins' not in text
text += f'''

2026-10-24 LATEST source1f9706a76 immutable1255pins inlinux-archives/P4-INTEGRATED, PR9DRAFT
https://github.com/prositesa/crypto/pull/9, allPR4..8 parentspreserved; main75694d7unchanged.
ConfirmedunsupportedKrakenpoolbudget repaired narrowly,3actualbaselineFAIL->7Windows+7nativeLinuxPASS,
independentdiffCLOSED. BinanceandmodeledrowarithmeticASTexact, mergedmath11LinuxPASS causallyreused.
ONEcombinedunchangedgatePID{processes['gate']['pid']}/exec95644, currentARMPID{processes['arm64']['pid']}/exec73517,
changedP5thorough10000PID{processes['p5']['pid']}/exec42632 RUNNING. OriginaloldR14thorough22320stillseparate,
no restart/repeated36campaign. Process/log/resultJSONinP4-INTEGRATED; readterminalbeforedoinganything.
Known5pytest/3collect/6mypy/115skip EXACTLYacceptedB1ledger owner/fingerprints,9sourcefilesunchanged,
proofknown-linux-ledger/accepted-proof.json; no vaultfix/ledgerrelaxation. OldARM925source0525only.
NEXT readcurrentgate/ARM/P5+oldthoroughresults/rawstats, repaironlynewfailed/affected, keepallRED/INFRA.
Userconcern: oldphase2statuswasstale, somebranchduplicationrootcauseswerenowfixed; noETA/%invented.
Allreviewersread-onlyuntilnewdisjointclaim; fullphaseacceptance remainsOPEN.
'''
memory.write_text(text, encoding='utf-8', newline='\n')
print(json.dumps({'source': manifest['head'], 'pids': {key: value['pid'] for key, value in processes.items()}}))
