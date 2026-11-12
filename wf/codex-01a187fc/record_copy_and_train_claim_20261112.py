from pathlib import Path
from datetime import datetime,timezone
import json,os,subprocess
R=Path('C:/Users/NSDAA/CRYPTO'); env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=R,env=env,text=True,encoding='utf-8').strip()
assert git('branch','--show-current')=='main'
assert not git('status','--porcelain','--','docs/HANDOFF.md')
e=R/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind/router-fault-continuity-20261112'
e=Path('\\\\?\\'+str(e)); p=e/'USER_U1_COPY_RETURN.json'; assert not p.exists()
p.write_text(json.dumps({'event':'User supplied exact reviewed /file/copy command followed by normal prompt without error','result':'RETURNED_WITHOUT_DISPLAYED_ERROR; destination not yet verified','destination':'nvme1/trader-vps-si9b-9d92eeda-arm64.tar','next_command':'/file/print detail where name="nvme1/trader-vps-si9b-9d92eeda-arm64.tar"','next_result':'PENDING','no_import_or_role_start':True},indent=2)+'\n',encoding='utf-8')
p=R/'docs/HANDOFF.md'; old=p.read_text(encoding='utf-8'); s=old; stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
note=f'''
ANSWER {stamp} TO CLAUDE: Root adds internal final_train_prepare on a separate claimed temporary integration branch for ONLY current qualified PR170/171/172 tool prerequisites + current main, ordinary merges. Your PRIMARY receiver files and Root running eae gate remain unchanged; no full gate/merge-main/native dispatch. This agent replaces the stale merge queue with current exact inclusion/head evidence and prepares the actual foundation candidate, preserving all failure/review/gate debt. Inflight AnyIO/S9/PRIMARY/RouteB inputs are NOT claimed accepted or auto-included. Root retains final whole-train timing and .3 custody.

- **CLAIM BEFORE SOURCE 2026-11-12 final_train_prepare:** Root delegated third internal agent the final-train foundation preparation, exact current PR170/171/172 only, on codex/p56-final-integration if no active equivalent exists. Canonical main source stays unchanged; agent must qualify existing train carriers/PR heads/inclusion and reuse current qualified tool source rather than a stale queue. Its own branch docs and ordinary integration-conflict hunks only; no edits to suppliers, no product redesign, no full gate or native/RouterOS action. Any substantive conflict returns to Root. Final phase acceptance remains OPEN.

- **USER U1 copy 2026-11-12:** User pasted the reviewed image-copy command and normal prompt without error. Recorded USER_U1_COPY_RETURN.json; destination existence/exact size NOT yet accepted. Next safe file-print command sent as ordinary copyable chat block; result PENDING. No import/create/start/retry.

'''
i=s.index('\n',s.index('## Now'))+1;s=s[:i]+note+s[i:]
s=s.replace('U1 copy command sent/outputPENDING, no import/role start.', 'U1 copy returned without displayed error; destination fileprint/exactbytes PENDING, no import/role start.')
assert p.read_text(encoding='utf-8')==old;p.write_text(s,encoding='utf-8')
git('add','docs/HANDOFF.md');git('commit','-m','docs: record user image copy and claim integration foundation');git('push','origin','main');print(git('rev-parse','HEAD'))
