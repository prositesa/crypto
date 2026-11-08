from __future__ import annotations
import hashlib,json,subprocess
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q=Path(__file__).parent
proof=json.loads((Q/'PHYSICAL_TEST_PROOF.json').read_text(encoding='utf-8'))
path='tests/unit/service/test_native_system_query_receiver.py'
assert hashlib.sha256((W/path).read_bytes()).hexdigest()==proof['test_sha256']
assert not subprocess.check_output(['git','diff','--name-only','9c8975dc4','--','src'],cwd=W,text=True).strip()
checks={'grade':'TEST_ONLY_PREPARATION_NATIVE2_PENDING','test_sha256':proof['test_sha256'],'actual_checks':[{'name':'full-config Ruff','exit':0,'chunk':'177134','stdout':'All checks passed!\n'},{'name':'format check','exit':0,'chunk':'6b77bf','stdout':'1 file already formatted\n'},{'name':'mypy1','exit':0,'chunk':'926229','stdout':'Success: no issues found in 1 source file\r\n'}],'no_host_product_test_imports':True,'native_schema11_and_NONE1_reused':True,'initial_preparation':'New callback Task reference needed explicit optional type/narrowing; new scenario branch allowance scoped onlyto exact B2 node. Wrong early same-named scenario comment anchor was restored; whole-module inverse proves allother nodes exact. Native13RED retained.'}
(Q/'PHYSICAL_CHECKS.json').write_text(json.dumps(checks,indent=2)+'\n',encoding='utf-8')
agent=W/'AGENTS.md'
text=agent.read_text(encoding='utf-8')
anchor='- Live coordination between assistants (user 2026-11-07,'
assert text.count(anchor)==1
lesson=('- Native fault controls must trace the original publisher exception contract before choosing a\n'
        '  raises oracle. Authenticate the exact injected cause and the same sole retained cleanup failure;\n'
        '  do not clear, filter or swallow additional retirement errors. Physical completion and freed\n'
        '  locks do not erase an unobserved pass: retain its original lease/COMMIT/installed-task identity\n'
        '  and prove the existing sticky availability refusal. Match a nested edit with its owning\n'
        '  function context; identical helper names or comments are not unique anchors.\n\n')
assert 'Native fault controls must trace the original publisher exception contract' not in text
agent.write_text(text.replace(anchor,lesson+anchor),encoding='utf-8')
hf=W/'docs/HANDOFF.md'
text=hf.read_text(encoding='utf-8')
state=('SOURCE_WIP product7f/adbe sourceunchanged; TESTONLY samecommit/claim78b766ee2 physicaltest7994572d. Actual13CLEANRED2+SCHEMA11PASS207.36s retained; originalNONE1PASS119.12s retained/no replay. '
       'Measured originalwrapper/retirement contracts corrected onlyin test: exactAuditWriteError+sentinel __cause__ +same sole quiesceExceptionGroup leaf; samepre-cancellease/realCOMMITreceipt/finalizedfinancialroot/installedtask/completiondone +stickyREAD_UNCONFIRMED, jobs/registry/locks/SQLoracles held. '
       'PHYSICAL_TEST_PROOF: all100oldasserts retained/123total, wholeoldmodule outsideauthorizednode+neededimport exact, ENTIRE NONE executableAST inverse exact, ALLproductsrc/schema11filebytes unchanged. '
       'FullRuff/format/mypy1GREEN PHYSICAL_CHECKS; cause097026b0/raw0973cfa5/publisher508addendum retained. No cleanup filtering/debtclear/30schange/productfix. '
       'NEXT cleanfrozen currentPG/RootONEtestdelta review then ONLYfailedphysical2 byRoot; noNONE/11 replay. Historicalreadonly PAUSED forRED2. Source/default/metadata16/historical/STREAMboot/H1H5/fullgates/merge/release/phase5+6OPEN. '
       'NormalSync91225terminalLOCK_HELD/nooverride, publicationdebt explicit; sourcework remains SAME156.')
prefixes=['SOURCE SYSTEM V2 CONSUMER CURRENT / recon_takeover / Root01a187fc / win-naji SAME156:','- **P5 E13/E17 native reconciliation runtime CURRENT:**','| P5 E13/E17 native reconciliation runtime | recon_takeover / Root01a187fc / win-naji SAME156 |']
lines=text.splitlines()
for prefix in prefixes:
    at=[i for i,line in enumerate(lines) if line.startswith(prefix)]
    assert len(at)==1
    lines[at[0]]=prefix+' '+state+(' |' if prefix.startswith('|') else '')
hf.write_text('\n'.join(lines)+'\n',encoding='utf-8')
subprocess.run(['git','diff','--check'],cwd=W,check=True)
subprocess.run(['git','add','--',path,'AGENTS.md','docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','Authenticate physical fault causes and retained cancellation debt'],cwd=W,check=True)
subprocess.run(['git','push','origin','HEAD'],cwd=W,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()
assert subprocess.check_output(['git','status','--porcelain=v1'],cwd=W,text=True).strip()==''
packet={'grade':'FROZEN_TEST_ONLY_FIXED_DELTA_REVIEW_READY_CURRENT_PG_PENDING','head':head,'test_sha256':proof['test_sha256'],'product':'7f08ec0b009b7b2c4f02d80a7cce7e3b94af3beb','all_product_source_and_schema11_bytes_unchanged':True,'artifacts':{name:hashlib.sha256((Q/name).read_bytes()).hexdigest() for name in ('PHYSICAL2_CAUSE_PROPOSAL.json','PHYSICAL_PUBLISHER_SITE.json','PHYSICAL_TEST_PROOF.json','PHYSICAL_CHECKS.json')},'selectors':proof['only_native_failed_selectors'],'no_PASS_scope_replay':True,'limits':'Only test expectations changed to measured original contract; no product/debt/30s change; native2stillpending.'}
(Q/'PHYSICAL_READY.json').write_text(json.dumps(packet,indent=2)+'\n',encoding='utf-8')
print(json.dumps(packet,indent=2))
