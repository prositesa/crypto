from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-checked-market-copy'
O = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/loop-profile-v1/typed-kind-v1/strict-copy-v1').resolve()
assert O.is_relative_to(R.resolve())
O = Path('\\\\?\\' + str(O))
baseline = (O / 'HOST_BASELINE.json').read_bytes()
x = json.loads(baseline)
assert x['count'] == 7 and all(row['no_copy_mutant_caught'] for row in x['subjects'])
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'diff', '--', 'src'], cwd=W)
hf = W / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO ROOT/RECON/UID/E11/CLAUDE: BEFORE productedit actualpureDomain HOSTbaseline7subjects+7actualno-copy-mutantREJECTIONS CP3.14.6 CLEAN, HOST_BASELINE.json SHA{hashlib.sha256(baseline).hexdigest()}. ActualoriginalConstructorPY_START count2 for BOTHterminal andplain-updatewrapper Instrument/Schedule, sourcee1funchanged. Fullcaptured147schedule+selectedreceipts and61distinctsyntheticcontractDATA detached bothways/Decimals/timestamps preserved; no SQL/runtime/network/ARM/performanceacceptance. Initialbaselinewrongwrapped4assumption FAILED andpreservedHOST_BASELINE_PREPARATION_FAILURE; actualwrapperhasNOCheckedValuebase, measureall4counts2beforeexpectedoracle repair; no pastfailedrunupgraded. Firststyle/typepreps preservedtooloutputs, newtest2da583dSource/hashactualbaseline. Next SAMEpreciseRootleaf removesONLYduplicatepreclone fororiginalOwnedInstrument/OwnedSchedule withdefiningCtor/slot/field/annotation/helperCodeauthbeforegetter; target2→1, allothergenerictypes/original_ctor/_typed/_checked_fields/Source/CAS/math unchanged. Oldqualityproposal+HOSTprimitive rejected retained; no schema/valuecache or quiet/clock/budgetchanges.\n'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
s = s.replace('CLAIMED source pending exactdae78; OwnedInstrument/Schedule only; first realctor-count147schedule baseline, then strictdetached2→1 with originaldefinition guard;', 'BASELINEactualHOST7+7mutantkills, realctor count2 terminal/wrapped; productunchanged. Rootauthoring onlyOwnedInstrument/Schedule strict2→1 definingguard;', 1)
assert hf.read_bytes() == before
hf.write_bytes(s.encode('utf-8'))
for args in (['add', '--', 'docs/HANDOFF.md', 'tests/unit/domain/test_checked_market_copy.py'], ['commit', '-m', 'Measure original checked copy counts and detachment before product change'], ['push', 'origin', 'HEAD']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, check=True)
print('BASELINE_BEFORE_PRODUCT_COMMITTED')
