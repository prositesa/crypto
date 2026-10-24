from pathlib import Path
import hashlib
import json
import subprocess
import sys
root=Path('C:/Users/NSDAA/CRYPTO');h4=root/'.cache/continuation-20261024/h4-execution';area=h4/'acceptance-proposals/mv01-16'
raw=(area/'acceptance-proposal.json').read_bytes();assert hashlib.sha256(raw).hexdigest()=='76e89eeb4725b6c1e5090b33ced82d63f07b8c8d0677eaf493faf3bbc5f714a6'
d=json.loads(raw)
assert set(d['manual_required_failure_signatures'])=={'H4-MV1-M1-1','H4-MV1-M1-4'}
assert d['late_scope_import_ids']==['H4-MV0-M0-5','H4-MV0-M0-6']
for row in d['rows']:
    if row['id']=='H4-MV1-M1-1':
        failure=row['actual_semantic_failure'];assert failure['exception_type']=='ValidationError' and 'an instrument repeats' in failure['message']
        assert failure['when']=='call' and 'RiskInputs(**input_fields(**overrides))' in failure['longrepr']
        assert 'spec.key' in row['application']['old'] and 'spec.symbol' in row['application']['new']
    if row['id']=='H4-MV1-M1-4':
        failure=row['actual_semantic_failure'];assert failure['exception_type']=='KeyError' and 'OKX_SWAP' in failure['message']
        assert failure['when']=='call' and 'pytest.raises(ValidationError, match="no instrument rule")' in failure['longrepr']
        assert 'rule = _SEGMENT_RULES[self.venue]' in failure['longrepr'] and failure['longrepr'].endswith('risk_inputs.py:559: KeyError')
approval={'schema':'h4-root-mv01-sixteen-qualification-v1','proposal_sha256':hashlib.sha256(raw).hexdigest(),'reviewer':'root','reviewed_exact_fixture_source_trace_and_late_import_proof':True,'phase_acceptance':False,'approved_payload_ids':sorted(row['id'] for row in d['rows']),'semantic_failure_signatures':d['manual_required_failure_signatures'],'late_scope_import_ids':d['late_scope_import_ids'],'exact_qualification':{'H4-MV1-M1-1':'Valid same bare symbol on distinct admitted venuekeys. Mutated RiskInputs uniqueness rejects these validfacts, actual fresh call ValidationError at input_support548; stable originalnamedcollection, modulehash and freshrestore verified. No fabricated validator internal frame or genericPydantic whitelist. RawINFRA unchanged.','H4-MV1-M1-4':'Existing explicit missing-row negative uses valid OKX spec and intentional partialrulemap. Mutated directlookup leaksKeyError atactualcall559 instead of required validatedrefusal. Exact class/message/node/trace pins only; no generalKeyError credit. RawINFRA unchanged.','H4-MV0-M0-5/M0-6':'Original configurephaseabsence retained. Actual final native sys.modules scope path/hash and exact before/afterfiles +originalnativecalls prove mutated realhelperloaded duringcollection. Immutableactualproofb0979bb3 qualifiesthese2only, no implicitpreload/importclaim.','M0-8four':'One originalobligation+fourrequiredspellings, actual nativeSRC_CODE304→305→304 inclusion andfullabsencejounalrestore, AssertionErrorVEN1 onoriginalnamedscanner; no scratchmoduleimportclaimed. All4distinct completepayloads, zeroown20extra.'},'scope':'CEF-source-bound sixteen newcompletepayloads, thirteenoriginals. Guardnewpackage/KR12producer changes require explicit impactassessment before finalscopeacceptance; no finalgate donated.'}
p=area/'root-qualification.json';assert not p.exists();p.write_text(json.dumps(approval,indent=2)+'\n',encoding='utf-8')
raise SystemExit(subprocess.call([sys.executable,'-I',str(area/'apply_after_root_review.py'),str(p)],cwd=root))
