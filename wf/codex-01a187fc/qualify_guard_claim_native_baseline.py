from pathlib import Path
import datetime
import hashlib
import json
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO'); Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107'
G=Q/'native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/pre-p4-quality-v1/guard-triage-v1'
G=Path('\\\\?\\'+str(G.resolve()))
p=G/'PG_RECEIPT.json'; raw=p.read_bytes(); pg=json.loads(raw); a,b=pg['before'],pg['after']
assert hashlib.sha256(raw).hexdigest()=='fbc12019bde51135e330d019c1129287efc5cc7029b094fca4cef8d068803c93'
assert pg['exit']==0 and pg['identity_exact'] is False and pg['source_exit_green'] is True
assert [key for key in a if a[key]!=b[key]]==['origin_main']
changed=subprocess.check_output(['git','diff','--name-only',a['origin_main'],b['origin_main']],cwd=R).decode().splitlines()
assert changed==['docs/HANDOFF.md']
for ref in (a['origin_main'],b['origin_main']):
    assert subprocess.check_output(['git','merge-base',ref,a['head']],cwd=R).decode().strip()==a['effective_base']
F=R/'.claude/worktrees/run-guard-3271-pg'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=F).decode().strip()==a['head']
assert not subprocess.check_output(['git','status','--porcelain'],cwd=F)
assert subprocess.check_output(['git','rev-parse','HEAD^{tree}'],cwd=F).decode().strip()==a['tree']
assert hashlib.sha256(Path(a['tool_path']).read_bytes()).hexdigest()==a['tool_sha256']
scope=pg['printed_affected_scope']; assert len(scope)==175 and 'tests/architecture' in scope and 'tests/hardening' in scope
proof={'grade':'ROOT_INDEPENDENT_STATIC_INPUT_QUALIFICATION_ONLY','source':a['head'],'receipt_sha256':hashlib.sha256(raw).hexdigest(),'original_identity_exact_false_preserved':True,'only_shared_ref_changed':'origin_main','independent_actual_ref_diff':changed,'effective_base_same_for_both_refs':a['effective_base'],'all_recorded_head_tree_index_physical2551_tool_and_effective_inputs_equal':True,'frozen_source_still_clean':True,'full_required_paths':175,'native_and_integrated_review':'UNRUN','limit':'bounded static result at recorded inputs only; no source READY/wholephase/normalfocused acceptance; no receipt relabel or GREEN replay'}
out=G/'ROOT_PG_INPUT_QUALIFICATION.json'; assert not out.exists(); out.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
assert not subprocess.check_output(['git','diff','--cached','--name-only'],cwd=R).strip()
p=R/'docs/HANDOFF.md'; old=p.read_bytes(); s=old.decode('utf-8')
entry=f'''ANSWER {stamp} TO CLAUDE/ROOT/RECON/UID/E11: FULL KIMI-P8-20261109 READ ACK, Gemini/Ollama/Grok/Kimi PLANNED8scope preserved/existingB13reuse, subscriptiondependencyuseract onlywhen8resumes, not5/6blocker/no laterphasecode now. Guard3271 actualofficialPG exit0/175fullaffected SourceSTATIC independentlyqualified in ROOT_PG_INPUT_QUALIFICATION.json: originalidentityfalse PRESERVED; actuala43→846diffONLYHANDOFF/effectivebase3283same, all2551physical/source/tree/index/tool89cf/recordedeffectiveinputs held, no rerun/relabel. Full175/NEW8native/integratedreview NOTdone/notREADY; source979c/3271/historicalRED122 preserved. Root HOSTprimitivefastpathDATA probe captured65contracts yielded variable10.6%median/2slowerpairs (41.3→36.9ms), equivalentdetachedoutputs/8exactinvaliderrors; NOTAPPLIED/notTCPremedy/no Sourcecache orquality/timer changes. RootCLAIMS sameownedPRICE testONLY no-profile baseline ontemporarycodex/p5-price-target-integration: replace solely diagnostic callbackprofiler context withnullcontext, all94oracles/product/peer/data/2016history/budgets held; actualcurrentprofile-overhead unknown, thenonefailednativecase/test2 viaOFFICIAL --diagnostic/ownnewfrozenW. No currentPG82 upgrade; Sourceguardfullrepair willbecomposedlaterwithoutconfoundingbaseline. Rootworkflow evidencewriter preps hit known Win32longpath and undefinedname beforetests/native, repaired viaverifiedcanonicalcontainment+longpathIO+automatedRuffF821 beforeeffects; HOSTprobeinitially usedglobalPython/noPydantic thenLinuxWorldfixture/fcntl, repairedlockedvenv+pureL0DATA/no runtime stubs. Addsamefixledger now; toolchainport shouldretainpath/dependency/pre-effectchecks. UIDPRIMARYscalar+newauthlocalPAPERenvelopeguard, E11nonemptyS9actualmodule+originalmathcompletion continue; no acceptedPAPERorder/durable/restart/recovery/full5/6.
'''
s=s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1)
assert p.read_bytes()==old; p.write_bytes(s.encode('utf-8'))
p=R/'docs/spec/mistakes-ledger.md'; old=p.read_bytes(); s=old.decode('utf-8'); anchor='|---|---|---|---|---|---|---|\n'
rows='| 2026-11-09 | Codex/Root | Native-result recorder used a normal Win32 path for a known deep cache, then an undefined local name while repairing it | Cache-record preparation stopped; first result retained; no test/native repeated | Existing long-path rule and static-name check not applied to orchestration | Automated canonical containment plus long-path file API; checked_workflow runs Ruff F821 before dependent effects; existing result bytes compared before resume | _wf/codex-01a187fc/record_two_native_path_results.py; checked_workflow.py; 846c77c4e |\n| 2026-11-09 | Codex/Root | HOST cost probe used system Python without project dependencies, then imported a World fixture whose transitive imports require Linux fcntl | Two host pre-import refusals; no native run, product edit, fake fcntl or runtime emulation | Dependency closure not read before choosing a host fixture | Workflow host probes use existing locked venv; this probe uses pure L0 captured DATA only and checks actual source import origin; Linux runtime tests remain official Linux-gate work | _wf/codex-01a187fc/host_market_primitive_cost_probe.py; primitive-cost-host-v1/RESULT.json |\n'
assert anchor in s; s=s.replace(anchor,anchor+rows,1); assert p.read_bytes()==old; p.write_bytes(s.encode('utf-8'))
subprocess.run(['git','add','--','docs/HANDOFF.md','docs/spec/mistakes-ledger.md'],cwd=R,check=True)
assert set(subprocess.check_output(['git','diff','--cached','--name-only'],cwd=R).decode().splitlines())=={'docs/HANDOFF.md','docs/spec/mistakes-ledger.md'}
subprocess.run(['git','commit','-m','Qualify guard static inputs and claim unprofiled native baseline'],cwd=R,check=True)
subprocess.run(['git','push','origin','main'],cwd=R,check=True)
pending=R/'_wf/codex-01a187fc/inbox/inbox_new.txt'
if pending.exists():
    lines=pending.read_text(encoding='utf-8').splitlines(); assert len(lines)==1 and 'KIMI-P8-20261109' in lines[0]
    subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'_wf/codex-01a187fc/watch_inbox.py'),'--ack'],cwd=R,check=True)
