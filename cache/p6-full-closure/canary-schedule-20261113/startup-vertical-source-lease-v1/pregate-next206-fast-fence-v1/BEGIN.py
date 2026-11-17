from pathlib import Path
import hashlib,json
E=Path(__file__).parent;B=E.parent/'pregate-private-history-fact-source-v1/repair-v2'
expected={'pregate.py':'95175c71a0ef4304fdf9ee8f4c843c335b4ae171a15ad9d9adea559b9e3aa7c6','historical_blob_fact.py':'b5664392da547e0e56a8f59ac8c0655330dbb9bd75c6ea0e0885dbbf5ed490e4','self_oracle_guard.py':'d01b18e0ecee4e6acccbe1c4fc9aa1d50455c3a6d84be1bb0b880a33160acc58'}
for name,digest in expected.items():
 raw=(B/'src'/name).read_bytes();assert hashlib.sha256(raw).hexdigest()==digest
 for stage in ('src','original'):
  p=E/stage/name;p.parent.mkdir(parents=True,exist_ok=True);assert not p.exists();p.write_bytes(raw)
for p in (B/'data').iterdir():
 if p.is_file():
  q=E/'data'/p.name;q.parent.mkdir(exist_ok=True);q.write_bytes(p.read_bytes())
raw=(B/'controls/check_private_history_policy.py').read_bytes();q=E/'controls/check_private_history_policy.py';q.parent.mkdir(exist_ok=True);q.write_bytes(raw)
policy=json.loads((B/'SOURCE_POLICY.json').read_text(encoding='utf-8'));policy['next206_fast_fence']='PENDING SOURCE ONLY; original policy/cadence unchanged';(E/'SOURCE_POLICY.json').write_text(json.dumps(policy,indent=2)+'\n',encoding='utf-8')
print('copied exact3, data5 and original74 controls')
