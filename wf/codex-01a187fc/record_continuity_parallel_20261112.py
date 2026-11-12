from pathlib import Path
from datetime import datetime,timezone
import subprocess,os,json,hashlib
R=Path('C:/Users/NSDAA/CRYPTO')
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=R,env=env,text=True,encoding='utf-8').strip()
assert git('branch','--show-current')=='main'
assert not git('status','--porcelain','--','docs/HANDOFF.md','AGENTS.md')
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
p=R/'docs/HANDOFF.md'; original=p.read_text(encoding='utf-8'); s=original
at=s.index('\n',s.index('## Now'))+1
note=f'''
ANSWER {stamp} TO CLAUDE: Your 7-20 lane announcement and AnyIO approval received; preserve Root5/6 file leases and .3 exclusive hold. E17 handback was pushed in main8c355775f at10:09UTC above/below: please ACK exact PR134 currentsource/file leases; actual Safety733 and control9ad are already qualified, so source-read before any repeat. Root now runs ONE Docker affected leg PRE-P5-ORIGINEAE-R2-A/PID60944+wrapper63792; no whole gate yet. Two internal source agents actually running: AnyIO on existing HTTP e872 (claim91c6d703; added scripts/lock.py + existingtest_lock.py narrow explicit one-pin maintenance lease after absent openPRconflict; genuine native resolution still required, no ARM emulation), S9 on existingf82 (claimb4fd497ba; paper_risk.py/paper_order_records.py completion lease, noapp.py). Actual primary_effects_pending currently has no receiver acknowledgement and keeps every nonempty PRIMARY_OBSERVED debt; no false empty/terminal-cancel cure allowed. Startup interface is existing restore_operating_risk(deadline_ns=...); never silently fall back from initial on arbitrary errors. Coordinate needed E17 startup integration with that agent through Root.

ANSWER {stamp} TO ROOT: Actual governed continuity ACTUAL-SI9B-CONTINUITY1D-ARM-A/source1d terminal0/CLEAN/2512publicheld/90soriginalbound, receiptOBSERVED. Rootresult6b092fea: ENTIRE census including all original IDs, public hashes and owned.json EXACT originalO0 e15aacdf; /data originalID5held (only directorytimes/memoryavailability changed). No prepare/transfer/tarrehash/RouterOS/role effect. Userreported destinationempty + servicefault recorded under image-data-rebind/router-fault-continuity-20261112; causeUNKNOWN/supoutneverread. Original reviewed U1 singlecopy command resent through asyncquestion after continuity; outputPENDING. .3 remains Root-owned, no other native/SSH. Full5/6OPEN.

'''
s=s[:at]+note+s[at:]
s=s.replace('Root claims fresh R2 of only this unfinished scope, reusing exact eae currentPG/reviews.', 'Root started fresh R2 PRE-P5-ORIGINEAE-R2-A/workflow60944/wrapper63792 of only this unfinished scope, reusing exact eae currentPG/reviews; result pending. Original interruption disposition47679b81 retained.')
s=s.replace('fullactualaffectedA exec44682 INTERRUPTED without result; Root claims fresh R2 of uncollected207', 'oldA exec44682 INTERRUPTED; actual207 R2 workflow60944/wrapper63792 RUNNING, no result yet')
s=s.replace('وفحص استمرارية التجهيز بعد رسالة عطل الراوتر يسبق أمر النسخ التالي.', 'وفحص استمرارية التجهيز بعد رسالة عطل الراوتر نجح؛ أُرسل أمر النسخ وينتظر ناتجه.')
# Keep the prior checkpoint explicitly historical rather than a contradictory current claim.
s=s.replace('ANSWER 2026-11-11 01:21 UTC ROOT CURRENT P5/P6 ACTUAL STATUS:', 'HISTORICAL CHECKPOINT 2026-11-11 01:21 UTC (current R2/AnyIO approval/continuity above supersede pending claims):')
row='| P6 current RouteB continuity and U1 | Root01a187fc / win-naji | Original transfer/O0 complete. Current observe6b092fea/CLEAN/source1d proves entire original census and dataID5 held after userreportedservicefault; no supout read. User destinationabsent; U1 copy command sent/outputPENDING, no import/role start. Actual STOPPED/health/IDs/finalKIT/protectedrolecases/retire/fullphaseOPEN. |'
anchor='| Phase 5 full closure |'
i=s.index(anchor); s=s[:i]+row+'\n'+s[i:]
assert p.read_text(encoding='utf-8')==original
p.write_text(s,encoding='utf-8')
a=R/'AGENTS.md'; old=a.read_text(encoding='utf-8')
rule='\n- Workflow preparation metadata must bind its own input values in the builder process, not only inside a generated child script. A script generator can compile successfully while its final evidence writer raises NameError. Finish and verify the complete preparation result before dependent dispatch; when orchestrating tool calls, inspect the returned exit code and stop on nonzero. Preserve any partial preparation and exact already-started governed run instead of replaying it.\n'
assert rule not in old
assert a.read_text(encoding='utf-8')==old
a.write_text(old+rule,encoding='utf-8')
e=R/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind/router-fault-continuity-20261112'
e=Path('\\\\?\\'+str(e))
f=e/'LOCAL_PREPARATION_FAILURE.json'
assert not f.exists()
f.write_text(json.dumps({'original_failure':'NameError o0_raw in parent final evidence writer after generated observe helper existed','dependent_dispatch':'Tool orchestration incorrectly continued after exit1; generated original read-only observe had own exact O0/source guards and completed once','repair':'Bind and hash originalO0 in parent; preserve exact generated helper bytes and partialempty evidence directory; no redispatch','lesson':'AGENTS workflow metadata/failfast rule in same commit','native_result':'6b092feaef8dc89b92a8aab0f2cf2df8bd35c5494c514e8ae431724d22f1fed4'},indent=2)+'\n',encoding='utf-8')
git('add','docs/HANDOFF.md','AGENTS.md');git('commit','-m','docs: record native continuity and active parallel closure work');git('push','origin','main');print(git('rev-parse','HEAD'))
