from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime'
Q=ROOT/'.cache/p6-full-closure/p5-native-order-machine-20261106/functional-wait-rule-20261106/recon-adoption-consumer-preflight/native-actor-registry-v1'
source='82ab3a8fec1e7465a20021b2866dde11523e5bbc';name='tests/unit/service/test_native_recon_adoption.py'
old=subprocess.check_output(['git','show','00bfa5881:'+name],cwd=WORK)
new=subprocess.check_output(['git','show',source+':'+name],cwd=WORK)
assert hashlib.sha256(old).hexdigest()=='63480aee47094ebd210e6c11b11338c1f112260b475389b2d1c50383d25e017c'
assert hashlib.sha256(new).hexdigest()=='89ce42ee26bf9a12809e4fdef37ad9f353d6ea9dc765b37527d128ded08a2807'
a,b=ast.parse(old.decode('utf-8')),ast.parse(new.decode('utf-8'))
named=lambda tree:{n.name:ast.dump(n,include_attributes=False) for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
before,after=named(a),named(b)
assert [n for n,v in before.items() if after.get(n)!=v]==['test_native_protection_refuses_donated_cover_without_committed_plan_origin']
assert [ast.dump(n,include_attributes=False) for n in ast.walk(a) if isinstance(n,ast.Assert)]==[ast.dump(n,include_attributes=False) for n in ast.walk(b) if isinstance(n,ast.Assert)]
review={'status':'ROOT_FIXTURE_ONLY_SOURCE_DELTA_REVIEW_CLOSED_ZERO','source':source,'base':'00bfa5881','file':name,'source_sha256':hashlib.sha256(new).hexdigest(),'old_assertions_and_other_named_nodes_exact':True,'review':'Root inspected original filled_rig and actual Cover fields. The old desk correctly has no Cover until protection. New explicitly untrusted negative DATA copies exact actual simulation binding/trade/fills/deadline into Cover; default remains PENDING. No protective/native send or readiness/source permission is created. Expected native missing-origin/foreign-client errors and DB/financial no-change assertions stay exact. This fixes only the two setup failures before their intended target.','native':'Only failed2 may run on exact guarded82ab; no11 replay/whole13 upgrade. Actual positive native restoration remains unqualified.','phase_accepted':False}
p=Q/'ROOT_PROTECTION_NEGATIVE_FIXTURE_REVIEW_82AB.json';p.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'status':review['status'],'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'path':str(p)}),flush=True)
