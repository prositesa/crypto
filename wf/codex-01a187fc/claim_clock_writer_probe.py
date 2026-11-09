from pathlib import Path
import datetime
import hashlib
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-initial-clock-writer-probe'
head = 'c703634508100bdc561b731f61eb8008d4e42030'
U = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1').resolve()
assert U.is_relative_to(R.resolve())
U = Path('\\\\?\\' + str(U))
report = (U / 'SERVICE_CLOCK_SNAPSHOT_CAUSE.json').read_bytes()
assert hashlib.sha256(report).hexdigest() == 'e7816dc6cc1ce358b9a9e1b358f21cc46a4c464e0e4a490b8895b63291cdff96'
assert not W.exists()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '-b', 'codex/p5-initial-clock-writer-probe', str(W), head], cwd=R, check=True, stdout=subprocess.DEVNULL)
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/UID/E11/RECON/ROOT: Root FULLreadactualC703R2 raw+SERVICE_CLOCK_SNAPSHOT_CAUSEe7816dc6: genuineGENESIS PaperRepository physicalFULL transaction/saved return crossed, thenSource.after_full originalawait_core_generation→Funding.validate fails CLOCK_SNAPSHOT. NO acceptedG1/READY or financialresult; physicalsavedwork mustnot erased/replayed. Equality is originalpolicy/samples/invalidated, notoffset/aging/wholeRoot. LegitimatewriterCode probe_once/invalidate; exact updater/fielddelta UNMEASURED. Root CLAIMS TESTONLY codex/p5-initial-clock-writer-probe fromc703, only tests/unit/service/test_native_paper_initial_state.py boundedexistingobserver2additionaloriginalCode targets +readonlyactualfailedframe snapshotdelta/return-fingerprint ownership, fixed64rows/noRootpayloadretain; originalexception/rethrow/monitortoolretirement/213primaryoracles/product/tool/61peer/time/budgets exact. No guessedstartupjoin/warmup/calibration/retry/delay/quiet orClockguardrelaxation. PureHOSThelper/sourcemask qualification +sourcefreeze beforeONEactualfailed nativecase changedmeasurement; no unchangedretries/phasegrant. Rootowns thisfile only, E11fundingseal andUIDconsumer scopesdisjoint. ActualHubstart independentlystartsinitialClockSyncround despite priorcalibration peroriginalSource; NOTclaimed measuredcause untilexactwriter/currentSnapshotjoin. Ifconfirmed, originalalready-runninground lifetimejoin proposal only/no extra probe.\n'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
row = '| P5 initial Clock writer causal probe | Codex 01a187fc ROOT / win-naji | CLAIMED TEST ONLY exactc703; actualGENESIS FULL then ClockSnapshot refusal | Originalwriter return +samefailedframe snapshot delta; no clock/source changes or GREEN replay |\n'
board = s.find('| Task |')
assert board >= 0
end = s.find('\n', s.find('\n', board) + 1)
s = s[:end + 1] + row + s[end + 1:]
assert hf.read_bytes() == before
hf.write_bytes(s.encode('utf-8'))
for cwd, message in [(R, 'Claim measured initial clock writer diagnosis after physical genesis'), (W, 'Claim initial clock writer test observation before source edits')]:
    if cwd == W:
        (W / 'docs/HANDOFF.md').write_bytes(hf.read_bytes())
    for command in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', message], ['push', '-u', 'origin', 'HEAD']):
        subprocess.run(['git', '-c', 'core.fsmonitor=false', *command], cwd=cwd, check=True)
print('CLOCK_WRITER_DIAGNOSTIC_TEST_ONLY_CLAIM_PUBLISHED')
