"""Exact author source inverse for the measured original Store receiver defect."""
import ast
from pathlib import Path
import subprocess
import hashlib
import json
from datetime import datetime, timezone

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime'
Q=Path(__file__).parent
BASE='71bf4e20ebc824eb096efe385b617094c4818561'
PATH='src/trader/store/repos/recon_runtime.py'
ERROR='RECON_ALGO_CHAIN_SOURCE_INTERVAL_CHANGED'

def sha(data): return hashlib.sha256(data).hexdigest()
def original(path): return subprocess.check_output(['git','-C',str(WT),'show',BASE+':'+path])

old=original(PATH)
new=(WT/PATH).read_bytes()
oldtree=ast.parse(old.decode('utf-8'))
tree=ast.parse(new.decode('utf-8'))
hits=[n for n in ast.walk(tree) if isinstance(n,ast.If) and len(n.body)==1
      and isinstance(n.body[0],ast.Raise) and isinstance(n.body[0].exc,ast.Call)
      and n.body[0].exc.args and isinstance(n.body[0].exc.args[0],ast.Constant)
      and n.body[0].exc.args[0].value==ERROR]
assert len(hits)==1
guard=hits[0]
queries=[n for n in ast.walk(guard) if isinstance(n,ast.Call)
         and isinstance(n.func,ast.Attribute) and n.func.attr=='query']
assert len(queries)==1
assert ast.literal_eval(queries[0].args[0])=='SELECT seq FROM audit_log WHERE action=? AND seq>? ORDER BY seq LIMIT 1'
parents=[(node,field,value) for node in ast.walk(tree) for field,value in ast.iter_fields(node)
         if isinstance(value,list) and guard in value]
assert len(parents)==1 and isinstance(parents[0][0],ast.For) and parents[0][1]=='body'
parents[0][2].remove(guard)
assert ast.dump(tree,include_attributes=False)==ast.dump(oldtree,include_attributes=False)
held=[
    'tests/unit/service/test_native_recon_algo_receiver.py',
    'src/trader/sys/service/recon_runtime.py',
    'src/trader/execution/protection.py',
]
assert all(original(p)==(WT/p).read_bytes() for p in held)
data={
    'utc':datetime.now(timezone.utc).isoformat(),
    'grade':'MEASURED_ORIGINAL_CAUSE_THEN_NARROW_SOURCE_REMEDY_NATIVE_AFTER_UNRUN',
    'claim_head':subprocess.check_output(['git','-C',str(WT),'rev-parse','HEAD']).decode().strip(),
    'original_cause_head':BASE,
    'original_cause_packet_sha256':sha((Q/'CROSS_FULL_MEASURED_CAUSE_AND_PRECISE_REMEDY.json').read_bytes()),
    'owner_release':'Root exact265325 ACK; own nested read query guard only and reserved57',
    'source_path':PATH,'before_sha256':sha(old),'after_sha256':sha(new),
    'whole_productmodule_inverse_ast_exact':True,
    'inverse':'Remove ONLY the new unique interval-refusal If node in the original nested read For body. Complete product module AST then equals actual measured71bf.',
    'guard_source':ast.get_source_segment(new.decode('utf-8'),guard),
    'query_sql_bytes_exact_to_original_bounded_marker_query':True,
    'original_helpers_protocols_codecs_marker5_fields_effects_custody_unchanged':True,
    'all87_test_bytes_exact':True,
    'other_held_paths_sha256':{p:sha((WT/p).read_bytes()) for p in held},
    'static_checks':{'Ruff':'GREEN','format':'GREEN','strict_mypy':'GREEN','actual_tool_chunk':'3a6cc4','actual_combined_exit':0},
    'author_preparation_refusals':[
        'Combined patch verification refused before any edit on an incomplete AGENTS marker.',
        'New guard formatting and long indented SQL literal fixed without changing SQL bytes.',
        'Initial inverse helper incorrectly sought the If immediately in read.body; its actual immediate parent is the original For body. Narrow source inverse then qualified. No product/native failure inferred.',
    ],
    'lesson57':'SAME actual fix; Root reserves57 and canonical56SYSTEM. Never overwrite canonical scanner51.',
    'prior_native':'Official71bf RED1failed1passed: sameFULL positive PASSED, actual crossFULL acceptance measured; original evidence retained.',
    'after_native':'UNRUN; clean current defaultPG +Root independent fixed-delta review required before actual pair -x.',
    'other_acceptance':'Source/native87/H1-H5/allowner/STREAMboot/SYSTEM/FOLLOW/Rootcensus/factory/PAPER/full/phase5+6 OPEN.',
}
(Q/'SOURCE_INTERVAL_FIX_PROOF.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
print('SOURCE_INTERVAL_FIX_PROOF',sha((Q/'SOURCE_INTERVAL_FIX_PROOF.json').read_bytes()))
print('Whole module inverse AST and all other Source/Desk/test bytes exact; native after UNRUN')
