"""Commit the bounded public closure, exact containment proof and current next step."""
from pathlib import Path
import ast
import hashlib
import importlib.util
import json

root=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
worker=root/'.cache/p5-workers/public-closure'
canon=Path('C:/Users/NSDAA/CRYPTO')
area=canon/'.cache/integration/p5-public-closure-20261124'
proof=json.loads((area/'adoption-proof.json').read_text(encoding='utf-8'))
comparison=json.loads((area/'input-comparison.json').read_text(encoding='utf-8'))
assert json.loads((area/'static-mypy/result.json').read_text(encoding='utf-8'))['exit']==0
assert all(row['exit']==0 for row in json.loads((area/'static-fakehub-final/result.json').read_text(encoding='utf-8'))['checks'])

def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

guard=module('g',root/'.cache/p5-closure-20261123/checked_git_evidence.py')
commit=module('c',canon/'_wf/codex-01a20b61/checked_commit.py')
before='f18795715d37c6c7e41c5d64eb71ffd055b1c4d1'
assert guard.git(worker,'rev-parse','HEAD')==before
assert all(hashlib.sha256((worker/path).read_bytes()).hexdigest()==row['incoming_sha256'] for path,row in comparison['rows'].items())
assert hashlib.sha256((worker/'src/trader/sys/service/server.py').read_bytes()).hexdigest()=='f50194f237cfd348a53f202ef786707b9041def2642abc506fef4acf98c5b30a'
for path,sha in proof['source_SHA256'].items():
    assert hashlib.sha256((worker/path).read_bytes()).hexdigest()==sha

handoff=worker/'docs/HANDOFF.md'
parts=handoff.read_text(encoding='utf-8').split('\n\n')
index,=[i for i,p in enumerate(parts) if p.startswith('- **P5-PUBLIC-CLOSURE-V3-20261124 / CLAIM:')]
parts[index]=('- **P5-PUBLIC-CLOSURE-V3-20261124 / SOURCE READY:** Root helper p5_public_closure/session01a20925/win-naji; branchcodex/p5-public-closure-20261124 overRoot45e. '
              'Claimf187 +normal sync67800 terminalLOCK_HELD before writes. Exactv3b137 public17 and fixture inputs contextually adopted:36changedfiles,40ownerrawSHAs match,5alreadyequal; '
              'FakePublicHub only3newmethods/tdimport, complete oldmoduleAST held; serverf501/private950/H3/19metadata/financial/sharedtools untouched. '
              'AST36/projectRuff+format/freshstrictMypy36 GREEN; one snippetformatRED preserved and corrected with ASTidentity, no product runtime. '
              'Canonical .cache/integration/p5-public-closure-20261124/{adoption-proof.json,static-mypy,static-ruff,static-fakehub-final}; priorproducer/semantic/R3/fixture3review hashes reused. '
              'Root next: official fullPG/allaffectedimporters and same integrated review, then Linux/native as required; H3currentfixture/scanner is separateowner debt. No phase acceptance.')
text='\n\n'.join(parts)
lines=text.splitlines(keepends=True)
index,=[i for i,line in enumerate(lines) if line.startswith('| P5-PUBLIC-CLOSURE-V3-20261124 |')]
lines[index]=('| P5-PUBLIC-CLOSURE-V3-20261124 | Root p5_public_closure/session01a20925/win-naji | Public17+fixture closure source ready,36changed/40exactownerSHAs/5alreadyequal; FakeHub3methods only. AST/Ruffformat/strictMypy36 GREEN. Evidence .cache/integration/p5-public-closure-20261124. Root fullPG/integratedreview/Linux next; H3separate. No runtime/native/phase claim. |\n')
handoff.write_text(''.join(lines),encoding='utf-8',newline='\n')
ledger=worker/'docs/spec/mistakes-ledger.md'
entry=('\n\n## 2026-11-24 — Public R3 consumers need their real producer and wire closure\n\n'
       'Actual Root30b fullpreGate95errors/9files and reviewF4 showed that taking the Core public server did not supply its actual Trade DTO/health_wire/page fitter, HubParts.display_rest and MarketHub read/detail/borrow producer. Root45e already restored the separately authorized public-only server; this bounded source change takes only P6 public-closure-v3 b137 existing released inputs. All40 current before images equal their explicitbase6b or alreadyequal target, so no newer Root edits are overwritten. Seventeen real public source files and their existing controls retain original timing, external validation, request ownership, runtime source and risk boundaries. Three legacy FakePublicHub methods deliberately refuse unsupported Trade calls rather than inventing data or weakening the public protocol.\n\n'
       'Automated source containment verifies every40 incoming SHA, all unleased status paths, exact serverf501/private950 and the entire prior test_server moduleAST after removing only the three methods/tdimport. Fresh strictMypy36 is GREEN, with the original one snippetformat refusal retained and only that file formatted under complete ASTidentity. Complete current-context gates/review/native acceptance remain Root obligations; H3 stays with its active scanner owner. Preparation refusals also remain: ZIP members are under measured source/ and base6b/ prefixes; fixed-column Git porcelain must use raw --porcelain=v1 -z bytes, never generic text.strip(). The latter is now guarded before path extraction so a leading status space cannot turn src/ into rc/ or conceal an ownership result. No Source17/privateSTATUS/financial/Gate/IMAGE/watch import or authority workaround accompanies this closure.\n')
ledger.write_text(ledger.read_text(encoding='utf-8').rstrip()+entry,encoding='utf-8',newline='\n')
owned=sorted(set(comparison['rows'])|{'tests/unit/service/test_server.py','docs/HANDOFF.md','docs/spec/mistakes-ledger.md'})
raw=guard.runner(['git','-C',str(worker),'status','--porcelain=v1','-z','--untracked-files=all']).stdout
status=[line for line in raw.decode('utf-8').split('\0') if line]
assert all(len(line)>3 and line[2]==' ' and line[0] not in 'RC' for line in status)
assert {line[3:] for line in status}<=set(owned)
commit.pipeline(worker,'Integrate the released public Trade producer and wire dependencies',owned,'HEAD:codex/p5-public-closure-20261124',guard.runner,expected_head=before)
head=guard.git(worker,'rev-parse','HEAD')
assert not guard.git(worker,'status','--porcelain')
changed=guard.git(worker,'diff','--name-only','45eaf1ad8078d0a668def4924f95ed7f54f3b7f0',head,'--','src','tests','scripts').splitlines()
assert set(changed)==set(proof['changed_paths'])
proof.update(head=head,clean_pushed=True,product_and_test_changed_files=len(changed),
             static_preparation='AST36_RUFF_FORMAT_GREEN_FRESH_STRICT_MYPY36_GREEN',
             authoritative_fullPG_and_runtime='PENDING_ROOT')
(area/'adoption-proof.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
for name in ('claim_public_closure_worker_20261124.py','prepare_public_closure_inputs_20261124.py',
             'adopt_public_closure_worker_20261124.py','verify_public_closure_adoption_20261124.py',
             'static_public_closure_worker_20261124.py','format_public_fakehub_20261124.py','commit_public_closure_worker_20261124.py'):
    (canon/'.cache/p5-closure-20261123'/name).write_bytes((root/'.cache/p5-closure-20261123'/name).read_bytes())
print(json.dumps({'status':'SOURCE_CANDIDATE_CLEAN_PUSHED','head':head,'changed_source_and_tests':len(changed),'runtime':False,'phase_acceptance':False}))
