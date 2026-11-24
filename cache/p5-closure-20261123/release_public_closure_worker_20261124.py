"""Record the existing selector without replaying checks, then release immutable source."""
from pathlib import Path
import hashlib
import importlib.util
import json

root=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
worker=root/'.cache/p5-workers/public-closure'
canon=Path('C:/Users/NSDAA/CRYPTO')
area=canon/'.cache/integration/p5-public-closure-20261124'
source_head='0ae1bf7c4f7c006b7a3ac0bfb027ce73ca69d3b6'

def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

guard=module('g',root/'.cache/p5-closure-20261123/checked_git_evidence.py')
commit=module('c',canon/'_wf/codex-01a20b61/checked_commit.py')
assert guard.git(worker,'rev-parse','HEAD')==source_head
assert not guard.git(worker,'status','--porcelain')
selector=json.loads((area/'selector.json').read_text(encoding='utf-8'))
assert selector['head']==source_head and len(selector['B'])==35 and len(selector['A'])==2 and selector['exit']==0
path=worker/'docs/HANDOFF.md'
text=path.read_text(encoding='utf-8')
old='Root next: official fullPG/allaffectedimporters and same integrated review, then Linux/native as required; H3currentfixture/scanner is separateowner debt. No phase acceptance.'
new=('RELEASE exactclean source0ae1bf7c4f7c006b7a3ac0bfb027ce73ca69d3b6 toRoot; official read-only selectorB35/A2/fence0, '
     'selector.json/stdout retained, NOT fullPG/runtime qualification. Allleasedsource paths returned; no further source edits. '
     'Root next: fullofficialPG/currentjoinedsource, same integrated review and actualLinux/native asrequired; H3currentfixture/scanner separateowner. No phase acceptance.')
assert text.count(old)==1
text=text.replace(old,new,1)
lines=text.splitlines(keepends=True)
idx,=[i for i,line in enumerate(lines) if line.startswith('| P5-PUBLIC-CLOSURE-V3-20261124 |')]
lines[idx]=('| P5-PUBLIC-CLOSURE-V3-20261124 | Root p5_public_closure/session01a20925/win-naji | RELEASED source0ae1bf7c4:36changed/40exactownerSHA/5alreadyequal, FakeHub3methods only; protectedallunleased. AST/Ruffformat/strictMypy36 GREEN; officialselector35B/2A/fence0 (selectiononly). Canonical .cache/integration/p5-public-closure-20261124. Root fullPG/review/gates next; no runtime/native/phase. |\n')
path.write_text(''.join(lines),encoding='utf-8',newline='\n')
commit.pipeline(worker,'docs: release public dependency closure and exact affected scope',['docs/HANDOFF.md'],'HEAD:codex/p5-public-closure-20261124',guard.runner,expected_head=source_head)
head=guard.git(worker,'rev-parse','HEAD')
assert not guard.git(worker,'diff',source_head,head,'--','src','tests','scripts')
assert not guard.git(worker,'status','--porcelain')
proof=json.loads((area/'adoption-proof.json').read_text(encoding='utf-8'))
delivery={'status':'RELEASED_CLEAN_PUSHED_SOURCE_ONLY','source_head':source_head,'head':head,
          'branch':'codex/p5-public-closure-20261124','worker':str(worker),
          'manifest':'p5-public-closure-v3/MANIFEST.json b137f697',
          'proof_sha256':hashlib.sha256((area/'adoption-proof.json').read_bytes()).hexdigest(),
          'source_and_test_files':len(proof['changed_paths']),'all40incoming_exact':True,
          'private_and_other_unleased_paths_held':True,'FakeHub_original_AST_held':True,
          'direct_static':'AST36/Ruffformat/freshstrictMypy36 GREEN','official_selector':{'B':35,'A':2,'fence_netnew':0,'scope':'SELECTION_ONLY'},
          'remaining':'Root fullPG/actual affectedimporters/same integratedreview/Linux/native; separateH3fixture/scanner; wholephase OPEN',
          'runtime':False,'phase_acceptance':False,'source_leases':'RETURNED_TO_ROOT'}
(area/'delivery.json').write_text(json.dumps(delivery,indent=2)+'\n',encoding='utf-8')
(canon/'.cache/p5-closure-20261123/release_public_closure_worker_20261124.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps(delivery))
