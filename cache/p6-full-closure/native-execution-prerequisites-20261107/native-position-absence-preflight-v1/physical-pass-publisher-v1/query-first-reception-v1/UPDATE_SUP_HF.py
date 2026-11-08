import hashlib
import json
from pathlib import Path

WT=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q=Path(__file__).parent
p=WT/'docs/HANDOFF.md'
s=p.read_text(encoding='utf-8')
proof=hashlib.sha256((Q/'SUPPLIER_PROOF.json').read_bytes()).hexdigest()
status=('SOURCE156 CURRENT / QUERY_SUPPLIER_SOURCE_WIP_NATIVE_AFTER_UNRUN. recon_takeover / Root01a187fc / win-naji SAME156 after claim1c5bdd, Root2678 release retained. Closed actual QUERY supplier protocol now validates original five-field OrderRow successor/prior+beforehash/revision/time/28immutable/11mutable bounds, SAME real FULL Writer/Audit/context, original contiguous DispatchEvidence/native dispatch, each actual physical fresh fill/audit/outbox and conditional terminal outcome. Original producer constructs one final row before its multiple-fresh-fill loop; each nested order payload matches that original row, zero-new-fill nonterminal has NO outbox. New action without native context refuses; old actions retain their exact five-positional call ABI and economic-anchor/cache/absence/position algorithms. Source/OMS/Desk/Domain/adoption bytes unchanged. Added27 UNRUN native cases (4 healthy real-producer partial/full/zeroNewFill/terminal,18 donated successors,5 broken physical lineage); all34 original named supplier nodes exact. Whole execution inverse exact except approved imports/projection/newvalidator/solehistorycallsite; SUPPLIER_PROOF '+proof+' under query-first-reception-v1. Rule62 SAMEfix. Current Ruff/format/mypy2 GREEN; original normal grant259 scan and controls/boundaries/signing zero findings; import contracts32 KEPT0broken (SUP_CHECKS/GRANTS). No native after/currentPG yet. Historical actual d862 class30PASS + interval2PASS retained; oldecb aggregateRED86PASS1FAIL and originalQUERYpositive RED1failed0passed14.84s before earliest discardcausalUNRUN remain explicit. All actual Source/default/PAPER/ARM/STREAMboot/SYSTEMstartup/FOLLOW effects/all-owner/full/verifiedmerge/release/phase5+6 OPEN. Normal sync83556 terminal1 LOCK_HELD, no override or mirror claim. NEXT frozen source to Root integratedreview plus fresh clean defaultPG; official healthy producer/bad-lineage and original adoptionpositive BEFORE earliest causal, no guessed earliest fix.')
lines=s.splitlines()
matches=[i for i,l in enumerate(lines) if l.startswith('SOURCE156 CURRENT /')]
assert len(matches)==1
lines[matches[0]]=status
matches=[i for i,l in enumerate(lines) if l.startswith('E13/E17 remains SOURCE_WIP on PR156.')]
assert len(matches)==1
lines[matches[0]]=('E13/E17 remains SOURCE_WIP on PR156. QUERY supplier strict original-causality integration +Rule62 source checkpoint; inverse exact/old34nodes exact/new27nativeUNRUN, Ruff/format/mypy2+259grants+32importcontracts GREEN STATIC. Currentclean defaultPG and integratedreview next. Historical Querypositive RED1FAIL0PASS before earliestcausalUNRUN, bounded class30PASS/interval2PASS preserved; no whole Source/default/PAPER/ARM/phase acceptance.')
matches=[i for i,l in enumerate(lines) if l.startswith('| E13/E17 native reconciliation runtime |')]
assert len(matches)==1
lines[matches[0]]=('| E13/E17 native reconciliation runtime | recon_takeover / Root01a187fc / win-naji; Root supplier owner/reviewer | SOURCE_WIP QUERY supplier original causal protocol +Rule62; old34testnodes/sourceinverse exact,new27nativeUNRUN; statics2/grants259/import32 GREEN. Prior QUERYpositiveRED1FAIL0PASS and earliestcausalUNRUN retained. Next currentcleanPG +ONE integratedreview/official healthy and badlineage; actual adoptionpositive before earliestcausal. Source/default/ARM/phase5+6 OPEN. |')
p.write_text('\n'.join(lines)+'\n',encoding='utf-8')
print('Updated existing Now, summary, workboard only',proof)
