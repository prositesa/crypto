"""Clarify entry-vs-NO_TRADE prose; record reproducible offline comparison contract."""
import hashlib
import json
from pathlib import Path

here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
cards=here/'role-cards-bp2-quality-candidate.json'
assert sha(cards)=='56ac1ea549dcf17d0f5187d62aeb72017a01e925dbee591bf82e9d1a126efae2'
raw=cards.read_bytes()
history=here/'history';history.mkdir(exist_ok=True)
previous=history/'role-cards-bp2-quality-candidate-revision1.json'
assert not previous.exists();previous.write_bytes(raw)
p=json.loads(raw)
old='Compare the proposed action against NO_TRADE explicitly. In rationale first state the strongest valid reason to choose NO_TRADE, then the specific cited evidence that makes your selected action preferable despite it.'
new='For ENTER_LONG or ENTER_SHORT, compare the proposed entry against NO_TRADE explicitly. In rationale first state the strongest valid reason to choose NO_TRADE, then the specific cited evidence that makes the proposed entry preferable despite it. For NO_TRADE, identify which evidence or feasibility requirement prevented an entry; do not invent a trade plan or a missed profit.'
assert p['role_cards']['FINAL'].count(old)==1
p['role_cards']['FINAL']=p['role_cards']['FINAL'].replace(old,new)
p['revision']=2;p['previous_revision_sha256']=hashlib.sha256(raw).hexdigest()
combined={r:p['common']+'\n\n'+text for r,text in p['role_cards'].items()}
p['combined_sha256']={r:hashlib.sha256(s.encode()).hexdigest() for r,s in combined.items()}
p['bytes']={r:len(s.encode()) for r,s in combined.items()}
assert max(p['bytes'].values())<4096
cards.write_text(json.dumps(p,ensure_ascii=False,indent=2)+'\n')
out=here/'paired-prompt-evaluation-contract.json'
assert not out.exists()
out.write_text(json.dumps({
 'status':'REVIEWABLE_OFFLINE_EVALUATION_CONTRACT_NOT_A_COMPLETED_BENCHMARK',
 'candidate_cards_sha256':sha(cards),
 'owners':['BrainB2/3/8/9','LearningLE3/4/11/13','Existingdecision-qualityrequirements179groups'],
 'unit':'Same eligible episode/symbol/horizon and original as-of market snapshot for baseline and candidate; immutable input/response records. No actualorder/model/provider/account/network call in preparation.',
 'record_fields':['episode_id','as_of','provider_id','provider_family','model_id','pinned_cli_version','role','charter_sha256','role_card_sha256','pack_sha256','project_context_sha256','calibration_snapshot_ref','routing_snapshot_ref','request_id','response_sha256','validator_outcome','grounding_outcome','latency','usage_estimate','label_available_after','later_label_ref','score_ref'],
 'comparison_controls':[
  'Pin charter/model/source data/allowed inputs/project history/cost model and role; change only the registered role-card variant. Both variants see the same pre-outcome information, including the same self-review. Role-focused context never silently changes common market facts or their provenance/hash.',
  'Separate episode selection, parameter tuning and later evaluation in time; fit calibration/weights only from labels already available at the decision cut. Preserve original look-ahead/embargo/overlap rules and current sample-support/gain/activation constraints instead of inventing new thresholds.',
  'Keep malformed, late, ungrounded, ABSTAIN, NO_TRADE and failed runs in denominators and reports. Do not relabel providerunavailable as an AI NO_TRADE or omit bad variants. Preserve every attempted prompt version and source epoch.',
  'Use existing code Brier/logloss/calibration logic for forecasts and code-measured net costs/risk for supported plan simulations. Confidence and a persuasive explanation are not measured value. Counterfactual plan fills remain labeled simulations, not bookedPnL.',
  'Report paired outcomes, uncertainty, drawdown/tail/cost/stability and role-specific value, not only win rate. Respect existing governance/ChampionChallenger criteria and mandatory independent Risk/quorum. Do not select a variant from the same evaluation sample and call it out-of-sample evidence.',
  'Historical replay may expose remembered later events through a model; label that threat and distinguish retrospective replay from subsequent forward shadow evidence. Never infer future economic edge from synthetic fixtures or a completed schema check.',
  'No liveprovider call or account entitlement is inferred by this contract. Runtime budget/readiness/attestation/secret-redaction gates and actual B8/B9 owner must exist before real collection.'
 ],
 'acceptance_dimensions':['schemaandgrounding','materialdissent','counterfactualNO_TRADEcomparison','concreteassumptionsandfailureconditions','sourceavailabilityhonesty','measuredconfidencecalibration','actualnetvalueandtailrisk','latencyandquota','deterministictestandreplayreproducibility'],
 'later_research':'Finetuning/custom models/quantitative assistance/orderflow are explicit research/integration work under existingresource/provenance/gates; no paidtraining, externaldata subscription, privateaccount access or unqualified feature is activated here.',
 'remaining':'Independent artifactreview; actual historicalepisode/label datasets and executable evaluator/replay owner; realproviderB6/B7/B8 integration; statistically supported comparison. This file does not establish prompt performance.'
},indent=2)+'\n')
print(json.dumps({'role_cards_sha256':sha(cards),'eval_contract_sha256':sha(out),'revision':2,'roles':len(combined)}))
