"""Finite measured Store repair lease; preserve disjoint Runtime/test ownership."""
from pathlib import Path
import hashlib
import importlib.util
import json

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON=Path('C:/Users/NSDAA/CRYPTO')
PACKET=ROOT/'.cache/p5-primary-source-reuse-20261125/proposal-v3'
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
g=module('observed_v3_ack_git',ROOT/'.cache/p5-closure-20261123/checked_git_evidence.py')
c=module('observed_v3_ack_commit',CANON/'_wf/codex-01a20b61/checked_commit.py')
head=g.git(ROOT,'rev-parse','HEAD')
assert not g.git(ROOT,'status','--porcelain')
g.runner(['git','-C',str(ROOT),'merge-base','--is-ancestor','d9589a886ed72ed608646f548b5ecccdcfbe53ac',head])
assert not g.git(ROOT,'diff','--name-only','984f1fa54a4bea4e3cca2d83b976cfbcf1527e27',head,'--','.',':(exclude)docs/**')
raw=(PACKET/'review-packet.json').read_bytes()
assert hashlib.sha256(raw).hexdigest()=='6d2dc7b621ab4cf963127fa25406e9c8e9e9507e8ed126e23ff31040dbb74da6'
assert hashlib.sha256((PACKET/'complete-proposal.patch').read_bytes()).hexdigest()=='ca3bf55c67218c1ebfc7c7d0c6fc60412c5b64bf4b19832c902cd268043759c6'
assert hashlib.sha256((PACKET/'formatted.patch').read_bytes()).hexdigest()=='06b87eaca9e27c8c802ad7dcbdce3dfa7adc582515472a4d5e81a7130c8a20de'
packet=json.loads(raw)
paths=packet['proposed_paths']
assert paths==['src/trader/store/repos/paper.py','src/trader/store/repos/paper_risk.py','tests/unit/service/test_native_paper_system_journal.py','tests/unit/store/test_primary_observed_source_after_own_full.py']
for path,digest in packet['source_preflight']['source_before'].items():
    assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest
assert not (ROOT/paths[-1]).exists()
g.git(ROOT,'apply','--check',str(PACKET/'complete-proposal.patch'))
note=('ROOT SOURCE ACK P5-JOURNAL-OWN-FULL-V3-20261125: SourceReuse sole tracked lease '
    'ONLY paper.py/paper_risk.py, two selector expressions in existing SystemJournal '
    '_fail_actual_post_full_source, and NEW test_primary_observed_source_after_own_full.py '
    '+own HF/lesson docs. Exact completepatchca3bf55c/productformatted06b87eac/'
    'reviewpacket6d2dc7b6; approved paperSHA37e403a2 (NOT preformat af4), riskSHAe1f22270. '
    'Original own-FULL predicate captured ONCE via NamedExpr; inverse/sync/verify/FULL/'
    'account/error/retire/return intact. Same synchronous observed Writer job uses existing '
    'job scope only; caches clear in finally. Reuse only validated economic DATA; actual '
    'postSync graph supplies strictly validated changed ledger/revision/head, every miss '
    'original capture, no cross-job cache/authority fence. Four genuine NEW controls '
    '(none/foreign-before-fingerprint/foreign-before-postSync/ownedrollback), canonical '
    'original oracle inside functional controls only; actual STEP/native5s credit OPEN. '
    'New test Mypy is explicitly UNRUN due absent unapproved target; actual current '
    'Mypy/fullPG/importer scope required after adoption, no waiver. Original error '
    'control selectors retargeted only to keep real postFULL fault injection; do not '
    'suppress any new body/cleanup error. CACHE advisory review found0 but actual '
    'combined source review debt stays OPEN. New isolated branch/worktree from this '
    'ACK, author claim+normal sync before bytes, actual source/static/fullPG then '
    'Root-owned controls/measurements; NO author runtime. Runtime/protection test '
    'lease is separate. One capture alone still leaves>=6.323s before Guard; other '
    'job-scope savings unmeasured,5s unresolved. Product5s6s/all18/full gates unchanged.')
path=ROOT/'docs/HANDOFF.md'
raw_hf=path.read_bytes()
rows=raw_hf.decode('utf-8').splitlines(keepends=True)
index,=[i for i,row in enumerate(rows) if row.startswith('- **Current P5 source:**')]
rows[index]=rows[index].rstrip('\n')+' '+note+'\n'
index,=[i for i,row in enumerate(rows) if row.startswith('| P5-JOURNAL-OWN-FULL-LATENCY-CACHE |')]
rows[index]='| P5-JOURNAL-OWN-FULL-LATENCY-CACHE | SourceReuse under Root01a20925 / win-naji | '+note+' |\n'
assert path.read_bytes()==raw_hf
path.write_text(''.join(rows),encoding='utf-8',newline='\n')
c.pipeline(ROOT,'docs: authorize measured own-FULL JOURNAL source reuse and real race controls',['docs/HANDOFF.md'],'HEAD:claude/p5-path-merge',g.runner,expected_head=head)
new=g.git(ROOT,'rev-parse','HEAD')
area=CANON/'.cache/integration/p5-continuity-20261124/observed-source-v3-20261125'
area.mkdir(exist_ok=False)
for name in ('review-packet.json','complete-proposal.patch','formatted.patch','final-source-proof.json'):
    (area/name).write_bytes((PACKET/name).read_bytes())
ack={'root_claim':new,'base_before_claim':head,'paths':paths,'complete_patch_sha256':packet['complete_proposal_patch_sha256'],'product_patch_sha256':packet['product_patch_sha256'],'actual_source_static_and_review':'PENDING','runtime_author':'REFUSED_ROOT_ONLY','horizon_5s':'OPEN','phase_acceptance':False}
(area/'root-source-ack.json').write_text(json.dumps(ack,indent=2)+'\n',encoding='utf-8')
path=CANON/'.cache/integration/p5-continuity-20261124/current-v7.json'
value=json.loads(path.read_text())
value.update(p5_root_head=new,p5_observed_source_v3=ack,next='Root old328696 causal diagnostic live; Core test-only source released, Runtime69e held until original RED. SourceReuse four-path source claim/sync/adopt/static next; integrated review/5s/full18 remainOPEN.')
path.write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')
(CANON/'.cache/p5-closure-20261123/ack_observed_source_reuse_v3.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps(ack))
