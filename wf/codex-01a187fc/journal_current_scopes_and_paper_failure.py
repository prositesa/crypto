"""Publish current strict affected legs and the measured unresolved native frontier."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
T=R/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/deploy-manifest-v1/link-remedy-v1/lock-fixture-v1'
S=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/local-snapshot-name-v1'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/typed-copy-contributor-v1/row-copy-v1/schedule-preinvoke-v1'
QN=Path('//?/' + Q.as_posix())
assert hashlib.sha256((S/'RECON_LOCAL_SNAPSHOT_NAME_INTEGRATED_SOURCE_REVIEW.json').read_bytes()).hexdigest()=='c327a1e0e83dcf8bb39ed69932e09c6d1aa179a8ad56e3fefcbe5a6afa1d0b7e'
for directory, pgname, head in [(T,'doc-carrier-pregate','6e9e65ac96637ad189193f027e26d4ebacaa9c4c'),(S,'current-pregate','f40793de6c6c00f651ea9d349cb62be04cc7942d')]:
    pg=json.loads((directory/pgname/'RESULT.json').read_bytes())
    assert pg['head']==head and pg['exit']==0 and pg['included_RAW_and_all_metadata_before_after_exact']
    path=directory/'ROOT_SCOPE.json'
    assert not path.exists()
    path.write_text(json.dumps(pg['actual_affected_paths'],indent=2)+'\n',encoding='utf-8')
p=QN/'DIAG-PAPER-ROWC446-ARM-A/ROOT_ACTUAL_RESULT.json'
assert hashlib.sha256(p.read_bytes()).hexdigest()=='78617903f8e2645a36a5302687e19cab01e0f3dcfcba1be686f391e9a0463c4e'
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
paper=f'ANSWER {stamp} TO ROOT: Actual originalfinancialPAPER c446 costOFF TERMINAL1FAIL/103.4s/CLEAN/complete+removedTRUE/78617903/public2563RAW+all2564metadataheld/secretnameREFUSED1. Failure stillBEFOREP4/PRIMARY/fill: actual3x4991m3m5mPUBLISHED/coverage0, later15m30m1h4h TIMEOUT→BUDGET_REFUSED/no bookrequests/61BREADTH_UNKNOWN. Recordedloopp995893ms/latencyp953135ms/resyncinvalid/traceoverflowTRUE/pagegradeUNKNOWN are observations, no performance/solecause claim. Source e4b0ef89diagnosis +cb612d82proposal prove499FULL/pagebackwardcorrect; genuinecontract8frames/14pages, no requestedrangefixturedefect. Clocklifetimeclosed originates actual HistoryBootstrap→PagingWorker→fetch_klines→exchange_now→estimate→require_current_metadata379; closedORloopclosed operands/orderUNKNOWN, secondarywithin1failedcase notseparateteardownERROR. Native71controls5902remainheld/no replay. Root next boundedmetadata-only Pythonstack sampling ofSAMEoriginaltest, preserving120s pytestwatchdog/14masks/COSTOFF/61peers/alloriginalasserts; no runtimeclockpatch orbudget/grant/funding change before actualcause. Old676RED andlocalprivateexclusionUNQUALIFIED retained.'
updates=[]
for repo in [R,R/'.claude/worktrees/p5-quality-copy-baseline']:
    p=repo/'docs/HANDOFF.md'
    text=p.read_text(encoding='utf-8')
    paras=text.split('\n\n')
    if repo==R:
        matches=[i for i,v in enumerate(paras) if v.startswith('ANSWER ') and 'RELEASE originalfinancialPAPER ONE' in v[:250]]
        assert len(matches)==1
        paras[matches[0]]=paper
        text='\n\n'.join(paras)
    else:
        marker='## Now (current entries only)\n\n'
        assert text.count(marker)==1
        text=text.replace(marker,marker+paper+'\n\n',1)
    if repo==R:
        marker='## Now (current entries only)\n\n'
        entry=f'ANSWER {stamp} TO ROOT/RECON/E11: PR171 f40793de6/treede000b72/packet429e29e3/SAMEreviewc327CLOSED0_SOURCE_ONLY/static2GREEN/defaultPG0/CLEAN/all2487RAWmetadata/7actualpaths/protectedABSENT. RootRELEASES FIRSTFORMALFULLAFFECTEDlocal7paths PRE-P56-SNAPSHOTF407-A ownrun-p56-snapshotf407-affected-a; includesold81+new7+actualarchitecture/SI5c/router/serial/Rootnamespace/control dependencies. PR170exactdoc6e9e/treebd466/defaultPG0/CLEAN/all2487RAWmetadata/4paths/protectedABSENT; sourceffaa+fixturee310CLOSED0. RootRELEASES FIRSTFORMALCURRENT4paths PRE-P6-DEPLOY6E9E-A ownrun-p6-deploy6e9e-affected-a. Unchanged845 WITHOUTdiagnostic/deltaoverride enforcesactualfullimportgraphscope; ownadapter assertsselectors EXACTcurrentPGlist, literalAST/reservednames beforeanyDocker. TwofocusedDockerjobs/max2owner/no wholegate. Originaldiagnostic1893+1factsNOTflagpromoted; oldprematurefullgateexit3/sourceheld/owncontainersnow0 remainsUNQUALIFIED_PROCESS, partiallogsretained/no wholeacceptance. NativePAPERterminal/ordinary.3free/noRolewindow. Later finaltrain/fullgates/review/merge remainmandatory; qualifieddevelopmentCLIthrowawayfixtureuse isnotproductdeploy/mainmerge.\n\n'
        text=text.replace(marker,marker+entry,1)
        lines=text.splitlines()
        for prefix,replacement in [
            ('| P5/P6 local snapshot protected-name refusal |','| P5/P6 local snapshot protected-name refusal | E11Sourceheld / ReconreviewCLOSED / Rootqualification / win-naji; DRAFTPR171 | Currentf407/429e/SAMEc327SOURCEclosed/static2/defaultPG0/all2487RAWmetadata/7affectedpaths/protectedABSENT. FIRSTformalwhole7affectedlocal PRE-P56-SNAPSHOTF407-A released/old81+new7+cross-owneractualdependencies; noimportsbyreview/no original71replay. Localprivateexclusiondebt held untilactualcontrols, nativefilterheld/finaltrain gates+review+merge pending. |'),
            ('| P5 current PAPER consumer integration |','| P5 current PAPER consumer integration | Root01a187fc / UIDactualcauseproposal / win-naji | Actualc446originalPAPER1FAIL7861/CLEAN/complete+removed;3x499published/coverage0/8frames14pagesneeded/noP4PRIMARYfill, recordedloopp995893/latencyp953135/sourcecauseUNKNOWN. Qualifiednative71PASS5902 held/local71fact303d privateexclusionUNQUALIFIED. Actualpage499FULL/progressioncorrect; nextboundedstacksamplingSAMEcase preservingwatchdog/masks/clock/61peers/oracles, no guessedfix orunchanged71repeat. |')]:
            found=[i for i,l in enumerate(lines) if l.startswith(prefix)]
            assert len(found)==1,prefix
            lines[found[0]]=replacement
        text='\n'.join(lines)+'\n'
    updates.append((p,text))
for p,text in updates:
    p.write_text(text,encoding='utf-8')
p=R/'AGENTS.md'
text=p.read_text(encoding='utf-8')
marker='## 5. Before you stop (or when a usage limit is near)'
assert text.count(marker)==1 and '(84)' not in text
text=text.replace(marker,'(84) A source snapshot applies the existing secret-name refusal to relative NAME strings BEFORE constructing, statting or reading any file Path, and prunes protected directories before descending. Keep the same policy in Docker and native packing, with a synthetic no-filesystem sentinel and healthy public-file controls. A run lacking that exclusion retains its real outcomes but gains no private-input qualification.\n\n'+marker,1)
p.write_text(text,encoding='utf-8')
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
g=['git','-c','core.fsmonitor=false']
for repo,branch,files in [(R/'.claude/worktrees/p5-quality-copy-baseline','codex/p5-quality-copy-baseline',['docs/HANDOFF.md']),(R,'main',['docs/HANDOFF.md','AGENTS.md'])]:
    subprocess.run(g+['add',*files],cwd=repo,env=env,check=True)
    subprocess.run(g+['commit','-m','Record unresolved native PAPER frontier and release current affected legs'],cwd=repo,env=env,check=True)
    subprocess.run(g+['push','origin',branch],cwd=repo,env=env,check=True)
