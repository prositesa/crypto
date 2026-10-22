"""Complete the role-card proposal without mutating its pinned six-role preimage."""
import ast
import hashlib
import json
from pathlib import Path

root=Path('C:/Users/NSDAA/CRYPTO'); here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
base=here/'role-cards-bp2-quality-candidate.json'; old=base.read_bytes()
assert sha(base)=='b2c7140afd5612ec983a2efad4d819c45804e7d4effcaa7442f9d6d5ff94b92f'
payload=json.loads(old)
catalog=root/'src/trader_domain/brain_catalog.py'; outputs=root/'src/trader_domain/brain_outputs.py'; pack=root/'src/trader_domain/brain_pack.py'
roles=next(n for n in ast.parse(catalog.read_bytes()).body if isinstance(n,ast.ClassDef) and n.name=='Role')
names={n.targets[0].id for n in roles.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name)}
assert names-set(payload['role_cards'])=={'PORTFOLIO'}
card=(
    'Review only the candidate and the portfolio facts actually supplied in validated context. '
    'For the current brain.pack.v1, account is None and the early brain has no book: '
    'set portfolio_effect to NOT_APPLICABLE; do not infer balances, positions, hedge effects, '
    'concentration or cross-asset correlations from prices, votes or vendor identities. '
    'Use the existing brain.advisor.v1 fields: place cited candidate-level observations in '
    'supporting and contradicting, and distinguish actual evidence from an unresolved assumption '
    'in thesis. Never call an absent portfolio check passed or turn missing data into zero exposure. '
    'If a later version supplies a reviewed typed portfolio context, assess only what it actually '
    'supports; this card creates no such source. Do not invent a numerical limit, override the '
    'independent Risk Engine or obstruct a necessary protective reduction. Stay within the supplied '
    'closed schema; an attractive thesis does not repair missing feasibility evidence.'
)
combined=payload['common']+'\n\n'+card
# Existing card builder separates common and card with two newlines; record that explicitly.
for role,text in payload['role_cards'].items():
    assert hashlib.sha256((payload['common']+'\n\n'+text).encode()).hexdigest()==payload['combined_sha256'][role]
out=here/'portfolio-role-card-bp2-addendum-root-20261022.json'; assert not out.exists()
out.write_text(json.dumps({'status':'REVIEWABLE_PROSE_ADDITIVE_PORTFOLIO_CARD_NO_ACTUAL_PROMPT_ADOPTION_OR_MEASURED_GAIN','base_relative_path':base.name,'base_sha256':sha(base),'finding':'Actual Role and AdvisorRole contain PORTFOLIO, but the six-role BP2 candidate omits it. Completing this prose proposal must respect early brain account=None and no book.','append_role_cards':{'PORTFOLIO':card},'composition':'base.common + two LF newlines + append_role_cards[PORTFOLIO], with human-owned charter still first under future application owner. No charter edited or created.','combined_sha256':hashlib.sha256(combined.encode()).hexdigest(),'combined_utf8_bytes':len(combined.encode()),'old_six_cards_and_hashes_raw_preserved':True,'all_seven_Role_names_covered_by_proposed_overlay':set(payload['role_cards'])|{'PORTFOLIO'}==names,'source_pins':{str(p.relative_to(root)):sha(p) for p in [catalog,outputs,pack]},'limits':'No real portfolio context/source, numerical risk rule, veto, schema, role admission, prompt assembly, model call, pairing score, quality/economic claim or application integration. Existing full-role-visible paired evaluation and actual B8 ownership remain required. Future account facts require separately reviewed closed schema and knowledge-time/provenance contract.','actual_source_docs_memory_changed':False,'functional_or_static_tests_executed':False},indent=2)+'\n',encoding='utf-8')
assert base.read_bytes()==old
print(json.dumps({'path':str(out),'sha256':sha(out),'combined_utf8_bytes':len(combined.encode())}))
