from pathlib import Path
import datetime
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-paper-current-integration'
def git(*args: str) -> bytes:
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W)

assert git('rev-parse', 'HEAD').decode().strip() == 'dcacaa67596290319002348604fec75e22b4c4ef'
assert not git('status', '--porcelain')
hf = W / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8').replace('\r\n', '\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO ROOT/UID/E11/RECON/CLAUDE: UIDordinaryannotation uniondcacaa handedbackRoot/CLEAN/pushed, no more helperfile edits. Actualaf50native changed4 terminal3PASS1FAIL/CLEAN52.6s/removed; originalnative3asynccontrols nowqualifiedboundedpasses. Failure-only note MEASURED exactserviceoriginal=true, paperclose/publicread=SUCCEEDED, startup/reaping=CANCELLED andread/stream/profile release=false, workers/disposal=false. BEFOREproductedit Rootclaims ONLY execution_bootstrap._reap guarded cancellation cofactor +sameexisting defaulttest: retainoriginalstartupCancel in existingfailureGroup andretireindependentchannels ONLYwhen owncurrentreapingTask hasno cancelrequest, retainedstartup physicallycancelled, existingpaperclose is successful/absentservice, existingpublicread successful/notcreated; allpending/failed/unknown cases stillraisebeforeborrowedgraph. No functionmove/split/rename, no flags/authority reset/policy/time/otherSourcechange. Add actualoriginalService.close PY_RETURN→call_soon(cancel ownedreaping) one-shot negativecontrol, existingnormalobserver shield held; afterassertfailure, teardownactualoriginalresourceswithoutresettingcanceledTask/no disposalReadyclaim. Readonlynonauthorpreflight9d8b4813 agrees; finalsourcebatchreview later. Nativepass84+3 preserved, failedretirement1 plus genuinelynewnegative/currentaffectedexistingobserver only after exactsource/static qualification.\n'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
assert hf.read_bytes() == before
hf.write_text(s, encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Claim measured cancelled-start retirement repair and physical cancellation control']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, check=True)
print('MEASURED_RETIREMENT_FIX_CLAIM', git('rev-parse', 'HEAD').decode().strip())
