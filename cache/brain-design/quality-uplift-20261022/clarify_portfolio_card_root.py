"""Apply the peer's one-phrase clarification, preserving the exact reviewed preimage."""
import hashlib
import json
from pathlib import Path

here=Path(__file__).resolve().parent; sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
target=here/'portfolio-role-card-bp2-addendum-root-20261022.json'
assert sha(target)=='05862435d1bf8f862fcaa7165ef1fb9a6ffdb2abe512af91315f6713e07fd4e9'
peer=here/'portfolio-role-card-independent-prose-peer-r11-v1.json'
assert sha(peer)=='11399b51a711ddbf320170227e467ffb234d358950f81761cd7de16ca84a4b11'
old=target.read_bytes(); payload=json.loads(old)
before=payload['append_role_cards']['PORTFOLIO']
assert before.count('the early brain has no book')==1
after=before.replace('the early brain has no book','the early brain has no portfolio holdings book',1)
base=here/payload['base_relative_path']; assert sha(base)==payload['base_sha256']
combined=json.loads(base.read_bytes())['common']+'\n\n'+after
history=here/'history/portfolio-role-card-addendum-revision1.json'; assert not history.exists(); history.write_bytes(old)
payload['append_role_cards']['PORTFOLIO']=after
payload['combined_sha256']=hashlib.sha256(combined.encode()).hexdigest()
payload['combined_utf8_bytes']=len(combined.encode())
payload['revision']=2; payload['previous_revision_sha256']=hashlib.sha256(old).hexdigest()
payload['peer_review_sha256']=sha(peer)
payload['peer_clarification']='Only no book -> no portfolio holdings book, because SymbolFacts.book already holds order-book facts. All schema, assumptions, risk and provenance clauses remain identical.'
assert target.read_bytes()==old; target.write_text(json.dumps(payload,indent=2)+'\n',encoding='utf-8')
assert sha(history)==payload['previous_revision_sha256']
assert json.loads(history.read_bytes())['append_role_cards']['PORTFOLIO']==after.replace('the early brain has no portfolio holdings book','the early brain has no book',1)
print(json.dumps({'path':str(target),'sha256':sha(target),'combined_sha256':payload['combined_sha256'],'combined_utf8_bytes':len(combined.encode()),'base_six_cards_unchanged':True,'no_tests_or_actual_adoption':True}))
