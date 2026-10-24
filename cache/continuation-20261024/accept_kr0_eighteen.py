from pathlib import Path
import hashlib
import json
import subprocess
import sys
root=Path('C:/Users/NSDAA/CRYPTO');area=root/'.cache/continuation-20261024/h4-execution/acceptance-proposals/kr0-eighteen'
raw=(area/'acceptance-proposal.json').read_bytes();assert hashlib.sha256(raw).hexdigest()=='b08d75f2f2ec7e92f57d83f7a5d45b666d0c299c55134423531af7c63036de9c'
d=json.loads(raw);assert len(d['rows'])==18 and all(row['raw_status']=='KILLED_CANDIDATE' for row in d['rows'])
assert d['runtime']['restored_pytest_executions']==0 and d['runtime']['source_unchanged'] and d['runtime']['private_fully_restored']
approval={'schema':'h4-root-kr0-eighteen-qualification-v1','reviewer':'root','proposal_sha256':hashlib.sha256(raw).hexdigest(),'reviewed_exact_actual_named_causes_origins_profile_and_restore':True,'approved_payload_ids':sorted(row['id'] for row in d['rows']),'preserved_supersessions_zero_credit':d['original_obligations']['root_superseded_zero_credit'],'phase_acceptance':False,'root_read':'All18 exactbodydiffs +actualoriginalnamednode/cause summaries reviewed. Mappedvenue/unit/HMAC literals, exactKrakenhost/readpath/auth/signing/private-frame validations, Binance site VEN1+threeDIDNOTRAISE, TOML realimportcontractset, originalVEN4tupleassert. Allfreshnativecallassertions only, no setup/import/collectioncredit; no claim later VEN4seedloops executed.','scope_limit':'SourceCEF only; 17freshGREENbaselines/35processes/1141executions/87actualcallassertions, gate500. Byte-exact per-row backups and fullsource/private inventories restore, no unrequestedrestoredpytest run fabricated. Rootoriginal20=18actualkills+2explicitKR1supersessionszero. Complete targets globallynew against972, zeroown20extra. FinalKR12 dependency/current-sourceimpact/H4/V open.'}
p=area/'root-qualification.json';assert not p.exists();p.write_text(json.dumps(approval,indent=2)+'\n',encoding='utf-8')
raise SystemExit(subprocess.call([sys.executable,'-I',str(area/'apply_after_root_review.py'),str(p)],cwd=root))
