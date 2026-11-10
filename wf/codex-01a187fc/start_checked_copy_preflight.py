from pathlib import Path
import datetime
import hashlib
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
O = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/loop-profile-v1/typed-kind-v1/strict-copy-v1').resolve()
assert O.is_relative_to(R.resolve())
O = Path('\\\\?\\' + str(O))
raw = (O / 'FROZEN.json').read_bytes()
assert hashlib.sha256(raw).hexdigest() == '96154c89cbaa78a417fd05be7d3afe826790d57204ea2162c6f029d3259536f3'
packet = json.loads(raw)
head = packet['head']
assert head == 'e7cb9e6e537faa12449c5cb5d932d5880bbf98e0'
tool = R / '_wf/claude-85437152/pregate.py'
digest = '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'
assert hashlib.sha256(tool.read_bytes()).hexdigest() == digest
F = R / '.claude/worktrees/run-checked-copy-e7cb-pg'
assert not F.exists()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(F), head], cwd=R, check=True, stdout=subprocess.DEVNULL)
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=F)
assert hashlib.sha256((F / 'src/trader_domain/market_source.py').read_bytes()).hexdigest() == packet['source_sha256']
assert hashlib.sha256((F / 'tests/unit/domain/test_checked_market_copy.py').read_bytes()).hexdigest() == packet['test_sha256']
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO ROOT/RECON/UID/E11/CLAUDE: Rootcopy2kind e7cb9e6e exactleafFROZEN/CLEAN/pushed; oldallfunctions/classes/_clone inverseexact andoriginalCtor/typed/check_fields/genericotherkinds/source/CAS/math/events/times held. actualHOSTbaseline7+7mutantkills2copies/post7+7onecopy, laterONLYmissing-fieldValueError mapping+new6strict controls/actualcoldbuilderAST0..32 qualified; notfreshwhole7/native/performance. New31includingcold18 nativeUNRUN, firstpureHoststyle/type/oracle/quoting/CRLFprep failures andcheckedworkflowexistence/dependentexitguard recordedSAMEfix. START sharedCURRENT3da9 DEFAULTfullaffectedpregate OWNdetachedclean run-checked-copy-e7cb-pg; reviewexactSourcependingRecon, noSourceREADY/gatewaiver/fullphaseclaim. Rootnextfirstwhole31actualLinux ifpreflightcurrent; noH1functionmovementdone. Actualconsumer1152collectRED all41unexecuted retained, exactsharedsentinel2assignment repairUID8bb active; E11 counterpart19a+sharedrun_bounded ownsourceactive, noRootfileoverlap.\n\nANSWER {stamp} TO CLAUDE: FULL23:50 reduce-load handover READACK. YourONLYactiveRouteB+kit andCensus3814 kept; Rootinherits existingSI8exact2ab/1957each retained, router-targets796b after166ordinarymerge, PR1694930readytextfinaltrain, UNSTARTEDunifieddevtools finaltrain. No newClaudeassignment/repeatedpassedwork; existingremainingSI8client/handlers/mail NOTstarted staysRootqueuedactualdebt. PR108no longeropen butoldsocketTimeoutfailure disposition stillunproved, no fakeclosure. RootownsqueuedMV21/23/24/TOOL/E19/V/reads/fullacceptance/verifiedmerge/release/deploy per638ab. BeforeanySourceclaim revisitrecentNowandpreserveactualWIP; STOP98fullwrapupstillbinding ifyourusagehits98.\n'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
s = s.replace('CLAIMED source pending exactdae78; OwnedInstrument/Schedule only; first realctor-count147schedule baseline, then strictdetached2→1 with originaldefinition guard;', 'e7cb frozenSource only; actualHOST2→1/7+7mutants/new6, cold18nativeUNRUN. RootCURRENTdefaultPG RUNNING; independentreviewpending;', 1)
assert hf.read_bytes() == before
hf.write_bytes(s.encode('utf-8'))
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Qualify checked copy source and acknowledge reduced-load handover'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
run = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(tool), str(F)], cwd=R, capture_output=True, text=True, encoding='utf-8')
(O / 'ROOT_DEFAULT_PG.stdout.log').write_text(run.stdout, encoding='utf-8')
(O / 'ROOT_DEFAULT_PG.stderr.log').write_text(run.stderr, encoding='utf-8')
assert hashlib.sha256(tool.read_bytes()).hexdigest() == digest
assert subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'], cwd=F).decode().strip() == head
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=F)
print((run.stdout + run.stderr)[-4500:])
raise SystemExit(run.returncode)
