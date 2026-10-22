"""Apply the two concrete independent prose/provenance findings; cache only."""
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
cards = here / 'role-cards-bp2-quality-candidate.json'
contract = here / 'paired-prompt-evaluation-contract.json'
peer = here / 'role-cards-paired-contract-independent-peer-r11-v1.json'
assert sha(cards) == '4eaeaaec86af1c6d818dc8507b58377ab0f778dd84314fc6e81487f4d64ac39a'
assert sha(contract) == '749efcf5ba53755feb8f799eb93fe50bd6a6a02d49c26717e746dbaa7060cd3e'
assert sha(peer) == '753e68c76bee345bc3f1deca614f71dd09b6ec177d5cbe4ee6aa5ebd2bd20a82'
for path, name in ((cards, 'role-cards-bp2-quality-candidate-revision2.json'),
                   (contract, 'paired-prompt-evaluation-contract-revision1.json')):
    saved = here / 'history' / name
    assert not saved.exists()
    saved.write_bytes(path.read_bytes())
p = json.loads(cards.read_bytes())
old = "Identify the bull's decisive assumption, evidence that would falsify your own view, and whether the disagreement is about facts, timing, costs or uncertainty."
new = "Identify the bull's decisive assumption when its answer is supplied. If no bull answer is visible, label a plausible long-case assumption as your own inference; never attribute it to an unseen answer. Use only actually supplied prior-round opinions. Identify evidence that would falsify your own view and whether the disagreement is about facts, timing, costs or uncertainty."
assert p['role_cards']['BEAR'].count(old) == 1
p['role_cards']['BEAR'] = p['role_cards']['BEAR'].replace(old, new)
old_common = 'use the existing data_used and Claim.ref or Factor.ref fields.'
new_common = 'use data_used and the citation fields present in your supplied schema. Do not add Claim or Factor fields to a Forecast output.'
assert p['common'].count(old_common) == 1
p['common'] = p['common'].replace(old_common, new_common)
p['revision'] = 3
p['previous_revision_sha256'] = sha(cards)
p['peer_findings_addressed'] = ['QP01', 'QP02 (paired contract)', 'optional schema-specific citation clarification']
combined = {r: p['common'] + '\n\n' + text for r, text in p['role_cards'].items()}
p['combined_sha256'] = {r: hashlib.sha256(s.encode()).hexdigest() for r, s in combined.items()}
p['bytes'] = {r: len(s.encode()) for r, s in combined.items()}
assert max(p['bytes'].values()) <= 4096
cards.write_text(json.dumps(p, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
q = json.loads(contract.read_bytes())
q['revision'] = 2
q['previous_revision_sha256'] = sha(contract)
q['candidate_cards_sha256'] = sha(cards)
q['record_fields'].insert(q['record_fields'].index('pack_sha256') + 1, 'exact_role_visible_request_bytes_sha256')
q['comparison_controls'].append(
    'Record the exact final role-visible request payload bytes hash, including visible section membership, SelfReview, prior-round answers and project context, alongside common pack_sha256. The current EvidencePack pack_sha256 excludes sections and self_review. Baseline and candidate must match all allowed input bytes except the registered role-card variant; record and compare the non-card input bytes separately when the card is embedded in the payload. This is an offline evidence-contract requirement, not a change to existing product wire schemas.'
)
q['scope_limit'] = 'A request payload may contain the registered differing role card, so whole-request hashes need not equal; the recorded exact payloads and non-card byte comparison must show only the declared card variation. No real input collection or prompt integration has run.'
contract.write_text(json.dumps(q, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'cards_sha256': sha(cards), 'contract_sha256': sha(contract), 'max_combined_bytes': max(p['bytes'].values()), 'actual_source_or_modelcall': False}))
