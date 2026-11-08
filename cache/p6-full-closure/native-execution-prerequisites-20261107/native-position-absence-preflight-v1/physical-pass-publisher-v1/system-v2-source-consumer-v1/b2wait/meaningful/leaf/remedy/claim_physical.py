from __future__ import annotations
import ast,hashlib,json,subprocess
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q=Path(__file__).parent
path='src/trader/risk/durable_repository.py'
tree=ast.parse((W/path).read_text(encoding='utf-8'))
kind=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='NativeReconOutcomeStore')
node=next(n for n in kind.body if isinstance(n,ast.FunctionDef) and n.name=='publish')
assert node.lineno==508
site={'grade':'SOURCE_PUBLISHER_SITE_ADDENDUM_ORIGINAL_CAUSE_PACKET_RETAINED','original_cause_sha256':hashlib.sha256((Q/'PHYSICAL2_CAUSE_PROPOSAL.json').read_bytes()).hexdigest(),'path':path,'node':'NativeReconOutcomeStore.publish','line':node.lineno,'AST_sha256':hashlib.sha256(ast.dump(node,include_attributes=False).encode('utf-8')).hexdigest(),'correction':'Original cause text and native stack were correct; its optional AST site filter used507 and omitted508. This additive exact site corrects that evidence-preparation omission, no source/native change.'}
(Q/'PHYSICAL_PUBLISHER_SITE.json').write_text(json.dumps(site,indent=2)+'\n',encoding='utf-8')
hf=W/'docs/HANDOFF.md'
text=hf.read_text(encoding='utf-8')
state=('SOURCE_WIP product7f/codeadbe3c94 unchanged/carrier9c. ActualROOT-RECON-PHYSICAL-SCHEMA13-ARM CLEAN complete207.36s: SCHEMA11PASS +physical2FAIL; originalNONE1PASS119.12s retained/no replay. '
       'Causepacket PHYSICAL2_CAUSE_PROPOSAL097026b0/raw0973cfa5 +publisher508siteaddendum retained. Rollback testexpectsrawRuntimeError but originalpublisher wrapsAuditWriteError thenexactretirementExceptionGroup; its SQL/financial assertions NOTreached. '
       'Cancel passedactualCOMMIT+closure/reducedqty/deadline/pendingrefs beforewrong1577None oracle; retire_pass legitimately retainsphysicallease whenlogicalobserverretiresbeforecompletion, stickyREAD_UNCONFIRMED not readiness. No productbug/fix claim. '
       'Root RELEASE TESTONLY samewholephysicaltest+imports/causeledgerlesson: claimBEFORECODE exactsentinel cause +same solequiescefailure; same pre-cancellease/realreceipt/finalized/installed/completion+locks/jobsretired/stickyrefusal; originalNONE Noneassert andallSQL/economic/30s oracles held. '
       'No Source/Store/RuntimeInputs/Domain/metadata product changes; current schema11native/NONE1acceptedbounded, oldREDs preserved. NEXT exacttestdelta/inverse/statics/currentPG/Rootreview then ONLYfailed2 native, no11/NONE replay. '
       'Historical-priorFULL readonlypreflight PAUSED forRED2, no trackedchanges. FullSource/default/metadata16/historical/STREAMboot/gates/release/phase5+6OPEN; normalSync91225pending/nooverride.')
prefixes=['SOURCE SYSTEM V2 CONSUMER CURRENT / recon_takeover / Root01a187fc / win-naji SAME156:','- **P5 E13/E17 native reconciliation runtime CURRENT:**','| P5 E13/E17 native reconciliation runtime | recon_takeover / Root01a187fc / win-naji SAME156 |']
lines=text.splitlines()
for prefix in prefixes:
    indexes=[i for i,line in enumerate(lines) if line.startswith(prefix)]
    assert len(indexes)==1
    lines[indexes[0]]=prefix+' '+state+(' |' if prefix.startswith('|') else '')
hf.write_text('\n'.join(lines)+'\n',encoding='utf-8')
subprocess.run(['git','diff','--check'],cwd=W,check=True)
subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','Record physical control oracle failures and claim test-only correction'],cwd=W,check=True)
subprocess.run(['git','push','origin','HEAD'],cwd=W,check=True)
