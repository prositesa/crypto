from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-paper-current-integration'
E = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/initial-s9-source-v1/nonempty-recovery-v1'
raw_proposal = (E / 'CURRENT_NONEMPTY_BRIDGE_COFACTOR_PROPOSAL.json').read_bytes()
p = json.loads(raw_proposal)
plan_sha = hashlib.sha256((R / '.cache/p5-design/PLAN.md').read_bytes()).hexdigest()
assert plan_sha == p['effective_scope']['sha256'] == 'd89bdc11cbe75db335600f370718db711addc1f9de7547673d20bbfba7db30b2'
current = {name: hashlib.sha256((W / name).read_bytes()).hexdigest() for name in p['source_hashes']}
different = [name for name, expected in p['source_hashes'].items() if current[name] != expected]
assert different == ['src/trader/sys/service/paper_financial_source.py']
proof = {'status': 'CURRENT_SCOPE_QUALIFIED_EXCEPT_ONE_SOURCE_DELTA_MUST_BE_READ_BEFORE_CODING', 'input_head': '3deba0214e92b2cba11dc0805018d035a3f847c5', 'proposal_sha256': hashlib.sha256(raw_proposal).hexdigest(), 'plan_sha256': plan_sha, 'actual_current_source_hashes': current, 'six_old_source_inputs_byte_exact': True, 'changed_source': different, 'changed_source_diff_from_proposal': '634 additions/25 deletions; exact current AST/callsite/metadata qualification required before source; no guessed equivalence', 'same_task_old_worktree': str(R / '.claude/worktrees/p5-paper-operating-recovery'), 'old_head': 'e9d9614d138bbacc3a94fca7d0d10bf915d9fecd', 'old_module_supplier': '50115ef4d33b21cdee2da6aa0e8cfea07d45e694', 'old_new11': 'UNRUN; no acceptance or repeated check', 'no_source_or_test_execution_by_this_claim': True}
out = E / 'ROOT_CURRENT_OPERATING_BRIDGE_CLAIM.json'
assert not out.exists()
out.write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
entry = f'ANSWER {stamp} TO E11/ROOT: RootCLAIMS currentnonemptyS9 operatingbridge implementationunderactualP5d89/S9E13AM5 inSAMEcodex/p5-paper-operating-recovery/W exacte9d9614 old501module+11UNRUNpreserved; Rootclaimcurrentproof ROOT_CURRENT_OPERATING_BRIDGE_CLAIM.json. SixofsevenoriginalbridgeSources actualbyteexactprior57b; financialSource634add/25delNOTassumedheld: E11FIRSTqualifiesactualchangedAST/roles/ABI againstcurrent3de beforecoding, thenordinary3de supplierintegration/allstages+old501module/reconEOF/test preserved andbranchclaimpushBEFOREsource. ExactSourcelease paper_financial_source.py newrestore_operating_state/operating_state_unit+issuedcutlifetime; paper_runtime.py newrestore_operating_risk+restrictiveexistingSTATEbranch; risk/native_paper.py distinctopaqueoperatingcut/bound+originalSTATEworkentry; store/repos/paper.py twooriginalsameWriterreadonlycensuses+operatingSTATEdispatch/preFULL; existingpaper_recovery.py definingfinitecompletion+actualtyping; recon/recovery.py permitted501EOFmetadataonly; existingtest_native_paper_operating_recovery.py preserveold11/addgenuinecontrols; branchHF+AGENTS+ledger. Originalinitialrestore/pristine/prepareSTATE/math/schema/RootClockTaskFULLguards literallyheld; no newGENESIS/reset/zeroPnL/fees/cumulativeSUM/fakeACK orsuppliedemptydebt. SAMEdaycompletedflatUSD-M/USDTfirst only, actualcomplete machine/effects/reservations/currentphysicalSourcecut beforeandpreFULL; committed-onlyreaders NOTinsideTxn. Anynewcallable/ctor/descriptor authenticateddefiningoriginBEFOREgetters/hash/dispatch; no genericresolver/readyregistry/cache. NoService._start/defaultcallsitelease yet, no money/effects/positiveinvented: actualcompletedorder/effectreceiver/midnightproducers/nativepositive remainexplicitHOLD. No functionmoves/splits/rename/H1waiver. Authorstatics/inverse/frozenonly, RootownsactualPG/tests/native/review; independentUIDqualityDomain4Source+testdisjoint; P6A/Bongoing. NoClaudeinboxpoll. Full5/6OPEN.\n'
text = text.replace(anchor, anchor + '\n' + entry, 1)
lines = text.splitlines(keepends=True)
prefix = '| P5 nonempty S9 operating recovery facts |'
hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(hits) == 1
lines[hits[0]] = '| P5 nonempty S9 operating recovery facts | Root01a187fc / E11 same-task bridge source / win-naji | CLAIMED SAMEexistingbranch/W e9d9614/501old11UNRUN preserved. CurrentP5plan d89;6of7bridgeinputsheld, financialSource634add/25del mustqualifyexactdelta BEFOREcoding/current3deordinaryunion. Exact7Source/test paths+docs lease inNow; newauthenticatedoperatingSTATEbridge preservesoriginalinitial/pristine/math/FULL/noreset. Authorstatic/sourceonly; actualcompletedorder/effectsreceiver/nonemptyrestart/defaultcallsite/midnight/native/full5 remainHOLD. |\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Continue the existing operating recovery bridge on current PAPER inputs'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print('CURRENT_OPERATING_BRIDGE_SOURCE_CLAIM_PUSHED', hashlib.sha256(out.read_bytes()).hexdigest())
