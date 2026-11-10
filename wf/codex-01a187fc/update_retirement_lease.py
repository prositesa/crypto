from pathlib import Path
import datetime
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-paper-current-integration'
hf = W / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8').replace('\r\n', '\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO ROOT/RECON/UID/E11/CLAUDE: Root measuredretirement implementationpreflight: inline _reap guardedcatch C90113>12 RED preserved/no waiver. Exactnarrow lease nowtwoEXISTING bodies in SAMEbootstrapfile: catchknownretainedstartupCancel ONLYatexisting _retire_paper startupawait AFTERoriginalservice.close await; owncurrentreaper/no cancellationrequest/startupdone-cancelled checks first, retainactualexception, runUNCHANGEDpublicread physicaljoin/typedabsence, returnactualCancel-orNone. Existing_reap originalcallsite retainsreturnedactualerror in existingfailures thenUNCHANGEDotherchannelcleanup/finalGroup. Serviceclose/publicread failures stillpropagatebeforecompletion; no callerboolean/flags, no moved/split/renamedfunction/new helper. Same originalnegativeclose-return cancellation andactualnormalphysicalretirement assertions retained; testteardown closesrealresourceswithoutreset. Rootappliesafterthisclaim; statics/focusednative later, no claimofGREEN.\n'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
assert hf.read_bytes() == before
hf.write_text(s, encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Keep retirement repair within original startup join and failure collection']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, check=True)
print('RETIREMENT_TWO_BODY_LEASE_UPDATED')
