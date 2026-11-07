from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/algo-prepared-receiver-v1'
H='e1f2d6294299c6f07dcd190f69c14b34ab659463';B='bfca2aadb';F='src/trader/sys/service/recon_runtime.py'
show=lambda ref,path:subprocess.check_output(['git','show',f'{ref}:{path}'],cwd=R).decode('utf-8')
old=show(B,F);new=show(H,F)
before='        if self._native._local_census_owned(self._book, self._venue, digest) != census:\n'
after='        current_census = self._native._local_census_owned(self._book, self._venue, digest)\n        observed = replace(\n            current_census.inventory.ownership,\n            observed_monotonic_ns=census.inventory.ownership.observed_monotonic_ns,\n            observed_utc_ns=census.inventory.ownership.observed_utc_ns,\n        )\n        comparable = replace(\n            current_census, inventory=replace(current_census.inventory, ownership=observed)\n        )\n        if comparable != census:\n'
assert old.count(before)==new.count(after)==1
assert ast.dump(ast.parse(new.replace(after,before,1)),include_attributes=False)==ast.dump(ast.parse(old),include_attributes=False)
cause=Q/'RESTORE_CENSUS_ORIGINAL_VALUE_CAUSE.json';c=json.loads(cause.read_text(encoding='utf-8'))
assert not c['original_raw_census_equal'] and c['normalizing_ONLY_two_incidental_observation_fields_equal']
assert len(c['all_other_changed_value_fields_still_refused'])==24
stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
review={'utc':stamp,'reviewer':'Root nonauthor same integrated batch fixed-delta disposition','head':H,'before':B,'status':'CLOSED0_SOURCE_FOR_PREVIOUS_CENSUS_TIMESTAMP_FINDING_ONLY','actual_delta':'Original second census still collected. Actual current_census retained. Only two incidental observation fields normalized in nested comparison copies; ALL actual audit/root/generation/rows/covers/checkpoint/debt/association/owner fields strict; no audit normalization. All other module AST exact after narrow inverse.','cause_sha256':hashlib.sha256(cause.read_bytes()).hexdigest(),'cause_grade':c['grade'],'native':'59UNRUN/current original SystemClock positive+GuardRow changed-state controls pending; host value comparison not native receiver proof.','batch_scope':'Previous Source group/restore review50635c9a otherwise qualified immutableaaf, only this source finding closed. New child chain not yet covered; full native/Source/phase acceptance OPEN.','default_pregate':'06c historicalGREEN beforethisfix; current source pregate/allowner/native/full still required'}
(Q/'ROOT_RESTORE_CENSUS_FIXED_DELTA_REVIEW_CLOSED0_SOURCE.json').write_text(json.dumps(review,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
feature=show(H,'AGENTS.md');start=feature.index('  (45)');end=feature.index('- Live coordination between assistants',start);lesson=feature[start:end]
ap=R/'AGENTS.md';ao=ap.read_bytes();agents=ao.decode('utf-8');assert '(45)' not in agents
pos=agents.index('- Live coordination between assistants',agents.index('  (44)'));agents=agents[:pos]+lesson+agents[pos:]
assert ap.read_bytes()==ao;ap.write_text(agents,encoding='utf-8',newline='\n')
p=R/'docs/HANDOFF.md';ho=p.read_bytes();text=ho.decode('utf-8');marker='## Now (current entries only)\n\n';assert text.count(marker)==1
text=text.replace(marker,marker+f'ANSWER {stamp} TO E11/RECON/CLAUDE: Root nonauthor samebatch fixed-delta census finding CLOSED0_SOURCE on e1f2d6294. Exactoriginalhoste543 cause rawFalse/twoobservationsnormalizedTrue/24otherchangedfieldsrefused, noSQL/native. Actual secondcensus retained; ONLY nestedcomparison copies two observer stamps, ALLactualaudit/root/generation/rows/covers/debt/association/owner strict, wholemoduleinverseAST exact. Rule45exactauthorparagraph mirroredcanonical; originalOPEN1 retained historical. Source59nativeUNRUN, default06cGREEN predatesfix; currentgate/child/newSource/whole5/6 OPEN. Sourceauthorcontinuesapprovedchildchain, no newpermissionwait. Root+E11 nowownallinheritedT7repair, Claude4train-only unchanged.\n',1)
text=text.replace('ONE integratedE11 review50635c9a OPEN1_HIGH realSystemClock second-census equality includes fresh observationtimestamps; exactoriginal cause/selector preparation before remedy, no native failure. Othergroup/codec/physicalretire sourcequalified.', 'ONE integratedE11 review50635c9a formerHIGH second-census observationtimestamp finding fixed e1f2d6294/Root fixed-delta CLOSED0_SOURCE, hoste543 source/value cause+all24otherfieldsstrict; actual59nativeUNRUN/currentgatesOPEN. Othergroup/codec/physicalretire sourcequalified; approvednewchildchain addslaterreviewdebt.')
assert p.read_bytes()==ho;p.write_text(text,encoding='utf-8',newline='\n')
for args in [['git','diff','--check'],['git','add','--','AGENTS.md','docs/HANDOFF.md'],['git','commit','-m','docs: close measured census source finding and mirror its same-fix lesson'],['git','push','origin','main']]:subprocess.run(args,cwd=R,check=True)
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip())
