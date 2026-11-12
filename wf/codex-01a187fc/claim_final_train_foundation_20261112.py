from pathlib import Path
from datetime import datetime, timezone
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
F=R/'.claude/worktrees/p56-final-integration'
B='codex/p56-final-integration'
E=R/'.cache/p6-full-closure/final-train-foundation-20261112'
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*args,cwd=R):
    return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=cwd,env=env,text=True,encoding='utf-8').strip()
assert not F.exists()
assert not git('for-each-ref','--format=%(refname)',f'refs/heads/{B}')
main=git('rev-parse','main')
heads={170:'3a8771be7fa963469f81c6db77ff1698cd00fc8e',171:'2e7f96937bb7b7a531101912c71a582917eceb63',172:'d1b51a108fbb8ebe8db69961a63ce69531cfe8a0'}
protected={h:git('ls-tree',h,'--','deploy/router/bootstrap.toml') for h in (main,*heads.values())}
assert all(value=='' for value in protected.values()), 'Measured main and all three supplier trees have no protected name'
assert git('merge-base',main,'04347b6b15303ddf0285bbcda011b7c0ac801693')=='04347b6b15303ddf0285bbcda011b7c0ac801693'
subprocess.run(['git','-c','core.fsmonitor=false','worktree','add','-b',B,str(F),main],cwd=R,env=env,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
p=F/'docs/HANDOFF.md'; old=p.read_text(encoding='utf-8')
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
note=f'\n- **CLAIM {stamp} Root/final_train_prepare / win-naji:** Continue authorized Phase5/6 final-train foundation on `{B}` from main `{main}`. Exact initial suppliers: PR170 {heads[170]}, PR171 {heads[171]}, PR172 {heads[172]}; only ordinary integration of their qualified tool/test sources and necessary documentation union. Old train-20261109a is already included in main, not a pending foundation. No supplier edits, full gate, native job, router action, main merge or ready/phase acceptance. Inflight quality/AnyIO/S9/PRIMARY/RouteB remain separate pending inputs. Exact dependency/evidence manifest is `.cache/p6-full-closure/final-train-foundation-20261112/`; Root owns canonical HANDOFF and final acceptance.\n\n'
i=old.index('\n',old.index('## Now'))+1
assert p.read_text(encoding='utf-8')==old
p.write_text(old[:i]+note+old[i:],encoding='utf-8')
rule='\n- When qualifying a protected path by Git metadata only, bind the expected presence or absence to each exact tree before indexing a blob row. A metadata-only OID from a different supplier does not imply that the path exists in main; never probe its physical path to resolve an absent row.\n'
a=F/'AGENTS.md'; text=a.read_text(encoding='utf-8'); a.write_text(text+rule,encoding='utf-8')
l=F/'docs/spec/mistakes-ledger.md'; text=l.read_text(encoding='utf-8'); l.write_text(text+'\n### 2026-11-12 final-train metadata preflight\n\nRoot/final_train_prepare initially indexed an empty Git ls-tree row for the protected name, assuming the metadata OID supplied for a different branch implied presence in main. The preparation stopped before branch/worktree/source mutation (IndexError). Measured main and all three PR suppliers have no such tracked name; the builder now asserts that exact absence before continuing, without any physical file access. AGENTS protected-metadata rule added in the same claim commit; original failure retained in final-train-foundation-20261112/PREPARATION_FAILURE.json.\n',encoding='utf-8')
git('add','docs/HANDOFF.md',cwd=F)
git('add','AGENTS.md','docs/spec/mistakes-ledger.md',cwd=F)
git('commit','-m','docs: claim final phase5 and phase6 tool foundation',cwd=F)
git('push','-u','origin',B,cwd=F)
E.mkdir(exist_ok=False)
(E/'PREPARATION_FAILURE.json').write_text(json.dumps({'error':'IndexError indexing empty protected ls-tree row','stage':'pre-claim before any worktree/branch/source mutation','cause':'OID expected from another supplier incorrectly implied presence in main','actual':'Protected name absent from main and PR170/171/172 Git trees','repair':'Exact per-tree absence assertion, no physical probe','effects':'No branch/worktree/source changes in failed attempt'},indent=2)+'\n',encoding='utf-8')
data={'main':main,'claim_head':git('rev-parse','HEAD',cwd=F),'branch':B,'worktree':str(F),'supplier_heads':heads,'old_train_in_main':'04347b6b15303ddf0285bbcda011b7c0ac801693','protected_metadata':protected,'status':'CLAIMED_BEFORE_ORDINARY_MERGES','checks':'NO_TEST_OR_GATE_RUN','created_utc':datetime.now(timezone.utc).isoformat()}
(E/'CLAIM.json').write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
print(json.dumps(data))
