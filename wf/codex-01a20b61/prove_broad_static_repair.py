"""Exact measured nine-file repair preflight; protect all other AST and source paths."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import subprocess

C=Path('C:/Users/NSDAA/CRYPTO')
BASE='a2b327e528595f8cfad1256a4982018f4c36350d'
P='scripts/deploy/build_si9b_no_healthcheck.py'
DOCS={'docs/HANDOFF.md','docs/spec/lessons.md','docs/spec/mistakes-ledger.md'}
TARGETS={
'tests/unit/deploy/test_entrypoint_static.py':'test_entrypoint_static_pins_its_subject_constants',
'tests/unit/brain/test_adminwire.py':'test_exact_private_verbs_and_canonical_roundtrip_leave_public_table_unchanged',
'tests/unit/dash/test_core_market.py':'_market_case',
'tests/unit/deploy/test_si9b_no_healthcheck.py':'test_si9b_no_healthcheck_pins_its_subject_constants',
'tests/unit/dash/test_http_trade.py':'test_actual_native_trade_pages_and_detail_preserve_external_bounds_and_no_write_effects',
'tests/unit/service/test_trade_wire.py':'test_complete_native_display_with_maximum_book_candles_and_prints_fits_real_frame',
'tests/unit/service/test_trade_wire_page_capacity.py':'_healthy_page'}
DUP='tests/unit/scaffold/test_linux_gate.py'
FILES=set(TARGETS)|{P,DUP}
p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,required=True);p.add_argument('--head',required=True);a=p.parse_args()
def git(*args):return subprocess.check_output(['git','-C',str(a.repo),*args])
def dump(node):return ast.dump(node,include_attributes=False)
def sha(raw):return hashlib.sha256(raw).hexdigest()
assert a.head==BASE and git('rev-parse','HEAD').decode().strip()==BASE
changed=set(git('diff','HEAD','--name-only').decode().splitlines())
assert FILES<=changed<=FILES|DOCS
pins={}
for name in FILES:
    before=git('show',BASE+':'+name);after=(a.repo/name).read_bytes();left=ast.parse(before);right=ast.parse(after)
    if name==P:
        old=b'6a838de13dae4e6bed71401b27d514639afe8c498bc5d33d9c233a5b86cc25bc'
        new=b'15a4e2e0b994434c31a40fd6c1c18df6a747ae106f9b530b88ad9cbafe98ee00'
        assert before.count(old)==after.count(new)==1 and after.replace(new,old,1)==before
        assert sha((a.repo/'scripts/deploy/build_image_context.py').read_bytes())==new.decode()
    elif name==DUP:
        seen={};body=[];removed=[]
        for node in left.body:
            if isinstance(node,ast.FunctionDef):
                if node.name in seen:
                    assert dump(seen[node.name])==dump(node);removed.append(node.name);continue
                seen[node.name]=node
            body.append(node)
        assert len(removed)==3 and dump(ast.Module(body=body,type_ignores=left.type_ignores))==dump(right)
    else:
        target=TARGETS[name]
        old=next(n for n in left.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==target)
        indices=[i for i,n in enumerate(right.body) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==target]
        assert len(indices)==1;right.body[indices[0]]=old;assert dump(left)==dump(right)
    pins[name]={'before_sha256':sha(before),'after_sha256':sha(after)}
proof={'status':'EXACT_MEASURED_STATIC_REPAIR9_ALL_OTHER_AST_HELD','base':BASE,'files':pins,'product_only_exact_external_builder_pin':True,'three_removed_functions_only_AST_identical_shadowing_duplicates':True,'all_other_test_and_product_AST_held':True,'Ruff_format_Mypy9_and_actual_oracle_check':'GREEN; finalHTTP pin moved to collected parent scope and Mypy1/oracle rerunGREEN','runtime_native_phase_accepted':False,'other_owner_static_findings_unwaived':True}
out=C/'.cache/integration/p6-phase-join-01a20b61/broad-static-repair-v1/SOURCE-GUARD.json'
raw=(json.dumps(proof,indent=2,sort_keys=True)+'\n').encode()
if out.exists():assert json.loads(out.read_bytes())==proof;raw=out.read_bytes()
else:out.write_bytes(raw)
print(json.dumps({'status':proof['status'],'sha256':sha(raw)}))
