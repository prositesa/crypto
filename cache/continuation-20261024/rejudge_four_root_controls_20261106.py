"""Reuse actual completed manual runs; never rerun or mutate their original receipts."""
from pathlib import Path
import ast
import hashlib
import json

R=Path('C:/Users/NSDAA/CRYPTO');P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
B=P/'implementation/p6/v3/native-preparation'
IMAGE='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
jobs=[(B/'root-manual-source896','P6-HELPER-NOSTART-896-ROOT','74c483e44953654183a2957b2f269163d8e0548fd290ad403a79fadb6220e58b',
 ['authenticated-local-refusal','authenticated-local-refusal-caller-cancel'],'dbcc0e7b4891f329e7e745ee28b9f7f0c83257012b2ef26cc030a86dd5ba164f'),
 (B/'root-manual-current-f324','P6-ACCOUNT-STORAGE-CURRENT-REMEDY-ROOT-R2','9159c859c06c8a8d61c7d2a438d27c1bf1790385c4bc378ead6251a1b675fcb5',
 ['one-shot-storage','retained-claim-orphan-history-refusal'],'54a28435cf3d1db4c8d102ce84026376859469679523bed21a63ac2d700f4f33')]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
decisions=[]
for basis,label,driver,controls,log_hash in jobs:
 out=basis/label;original=(out/'result.json').read_bytes();record=json.loads(original)
 m=json.loads((basis/'manifest.json').read_text(encoding='utf-8'))
 assert record['qualified'] is False and record['exit']==0 and record['timed_out'] is False
 assert record['before']==record['after']==[] and record['image_before']==record['image_after']==IMAGE
 assert record['runner_script_sha256']==driver and sha(out/'raw.log')==record['log_sha256']==log_hash
 assert sha(basis/'frozen.zip')==m['archive_sha256']
 assert all(sha(basis/'source'/n)==h for n,h in m['files'].items())
 raw=(out/'raw.log').read_text(encoding='utf-8')
 values=[json.loads(s[len('LINUX-GATE-RESULT '):]) for s in raw.splitlines() if s.startswith('LINUX-GATE-RESULT ')]
 assert len(values)==1 and values[0]==record['native']
 native=values[0];assert set(native)=={'started_utc','machine','python','max_rss_kib','steps'}
 assert native['machine']=='x86_64' and native['python']=='3.14.8'
 steps=native['steps'];assert set(steps)=={'snapshot','install','run'}
 assert all(type(v['exit']) is int and v['exit']==0 for v in steps.values())
 assert steps['snapshot']['files']==m['file_count']==len(m['files']) and steps['snapshot']['skipped']==0
 emitter=ast.parse((basis/'source/scripts/linux_gate.py').read_text(encoding='utf-8'))
 cls=next(x for x in emitter.body if isinstance(x,ast.ClassDef) and x.name=='_InnerRun')
 finish=next(x for x in cls.body if isinstance(x,ast.FunctionDef) and x.name=='finish')
 result_dict=next(x.value for x in finish.body if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='result' for t in x.targets))
 assert isinstance(result_dict,ast.Dict) and {k.value for k in result_dict.keys}==set(native)
 report=record['report'];assert set(report)=={'status','controls','account_or_release_accepted','uid1120_or_arm_accepted'}
 assert report['status']=='ROOT_BOUNDED_MANUAL_ONLY_PASS' and report['controls']==controls
 assert report['account_or_release_accepted'] is False and report['uid1120_or_arm_accepted'] is False
 assert all(sha(out/'retained'/n)==h for n,h in record['retained'].items())
 warning='exception in shielded future' in raw
 decision={'state':'QUALIFIED_BOUNDED_MANUAL_ASSERTIONS_ONLY_BY_OFFICIAL_RUN_SCHEMA',
  'source_head':m['head'],'files':m['file_count'],'archive_sha256':m['archive_sha256'],
  'original_receipt_sha256':hashlib.sha256(original).hexdigest(),'original_qualified_false_preserved':True,
  'log_sha256':log_hash,'driver_sha256':driver,'official_RUN_emitter_sha256':sha(basis/'source/scripts/linux_gate.py'),
  'schema_correction':'Native _InnerRun.finish RUN schema has five exact fields and no complete flag. Strict completed snapshot/install/run exits0, zero skipped, exactfilecount+source+ZIP+image guards and exact manual report all independently verified.',
  'controls':controls,'kernel_warning_preserved':warning,
  'warning_debt':'Helper cancellation schedule prints unobserved shielded-future StatusNotStartedError; bounded assertions pass, full helper lifecycle/wholefinding not closed.' if warning else None,
  'not_accepted':['UID1120 caller','ARM Root','actual CLI/profile','factory/topology','release','whole helper finding','Phases5/6'],
  'native_replayed':False,'phase_closed':False}
 target=out/'OFFLINE_RUN_SCHEMA_REJUDGEMENT.json';assert not target.exists()
 target.write_text(json.dumps(decision,indent=2)+'\n',encoding='utf-8')
 assert (out/'result.json').read_bytes()==original
 decisions.append({'label':label,'new_decision_sha256':sha(target),'controls':controls,'warning_debt':warning})
summary=P/'FOUR_ROOT_CONTROLS_OFFLINE_SCHEMA_REJUDGE.json';assert not summary.exists()
summary.write_text(json.dumps(decisions,indent=2)+'\n',encoding='utf-8')
print(json.dumps(decisions),flush=True)
