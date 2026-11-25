from pathlib import Path
from datetime import datetime, timezone
import hashlib
import importlib.util
import json

R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C=Path('C:/Users/NSDAA/CRYPTO')
A=C/'.cache/integration/p5-continuity-20261124'
H='22efb1970c3c6df26115e9d6c6c47eb36cdd56b4'
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
g=module('measured_static_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py')
c=module('measured_static_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==H and not g.git(R,'status','--porcelain')
area=A/'integrated-p5-current/PG-P5-MEASURED-CAUSES-22efb1'
pg=json.loads((area/'result.json').read_text())
archive=json.loads((area/'archive.json').read_text())
assert pg['head']==H and pg['exit']==0 and json.loads((area/'cleanup.json').read_text())['removed']
stdout=(area/'stdout.txt').read_text()
assert 'PREGATE-LEG-A []' in stdout and 'leg B on the 42 affected paths:' in stdout
path=R/'.cache/p5-closure-20261123/review/p5-financial-8314.json'
raw=path.read_bytes()
review=json.loads(raw)
assert review['head']==H and review['status']=='CLOSED0_SOURCE_REVIEW_ONLY' and not review['findings'] and review['combined_source_review_complete']
digest=hashlib.sha256(raw).hexdigest()
message=('Current actual22efb197 has Core retained pure-work existing scope29dde +SourceReuse real live-peer/production-observation fixtureb49 +exact pre-profiler Fill2cd. Actual frozen full static delta GREEN0/42B/Aempty/fence0, archive '+archive['sha256']+', owned frozen removed. SAME exact source C0 CLOSED0/'+digest+'. Every original product guard/order remains; fixture preserves all original assertions plus original replayed-result assertion, no TTL/product5s6s lift. Completed intrusive CPU measurement is retired, original timed scenario/finite earlier observers held. ROOT RUN CLAIM fresh DIAG-P5-FIX-22efb1-NEW4/B/NB: current changed scenarios only, x86 Root4/global6 actual capacity before dispatch; P5 native test3 only with actual readonly load, no product tests/other target/foreign stop. No current runtime result or savings claimed. Earlier causal observations/Writer UNKNOWN/native origin UNREACHED and all failures remain archived. Required42B and earlier broader A/B/fullLinux/native/hardening/mutations/all18/final integrated review/verified merge/release/deploy OPEN.')
replacements={
 '- **P5-VERIFIED-SOURCE-UNION-':'- **P5-VERIFIED-SOURCE-UNION-20261125:** Exact layered42f4/d209/b2/d62 and measured-cause22ef proofs are in canonical continuity. Core pure scope and live-peer fixture are adopted; intrusive CPU observer retired by exact Fill2cd restoration. Latest evidence below.\n',
 '- **P5-PR216-CURRENT-MAIN-DOC-UNION-':'- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Draft PR216 current22ef; static42B/Aempty and exact source review terminalGREEN, changed diagnostics next. Full final integration/acceptance/merge/release/deploy OPEN.\n',
 '- **P5-SYSTEM-SOURCE-REUSE-CURRENT-':'- **P5-SYSTEM-SOURCE-REUSE-CURRENT-20261124:** Original bounded SYSTEM controls retained; latest NEW4 quiet-peer fixture repair adopted22ef with real canaries/observation/replay preserved. Current changed diagnostic result pending, not pass credit.\n',
 '- **Current P5 source:**':'- **Current P5 source:** '+message+'\n',
 '| Phase5 full closure |':'| Phase5 full closure | Root Codex01a20925 / NAJI | Current22ef static42B/Aempty/source C0 GREEN. Fresh changed diagnostics claimed; all18/full acceptance OPEN. See Current P5 source. |\n',
 '| P5-FILL-PROTECTION-20261124 |':'| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / NAJI | Current22ef existing Retained pure scope +original Fill2cd; static/source C0 GREEN, original x86/test3+actual load next. Original5s/6s/currentness/FULL held; no savings/pass claimed. |\n',
 '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |':'| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / NAJI | Core source29dde adopted22ef, actual source review/full staticGREEN. Existing financial job scope around synchronous backend.publish only; all checks/order and separate Writer scopes held. CPU profiler retired after archived measurement. Changed original run next. |\n',
 '| P5-JOURNAL-OWN-FULL-LATENCY-CACHE |':'| P5-JOURNAL-OWN-FULL-LATENCY-CACHE | Root Codex01a20925 / NAJI | SourceReuse fixtureb49 adopted22ef, actual static/source C0 GREEN. Existing real live-peer +production observations +ca81 separate submit boundary; all original assertions/repeat semantics held. Changed NEW4 next; actual required controls not yet passed. |\n',
}
path=R/'docs/HANDOFF.md'
lines=path.read_text().splitlines(keepends=True)
for prefix,replacement in replacements.items():
    index,=[i for i,line in enumerate(lines) if line.startswith(prefix)]
    lines[index]=replacement
path.write_text(''.join(lines),newline='\n')
path=R/'docs/evidence/phase-5/report.md'
lines=path.read_text().splitlines(keepends=True)
index,=[i for i,line in enumerate(lines) if line.startswith('Current checkpoint (2026-11-24):')]
lines[index]='Current checkpoint (2026-11-24): '+message+'\n'
path.write_text(''.join(lines),newline='\n')
c.pipeline(R,'docs: bind measured-cause gates and original-scenario run claim',['docs/HANDOFF.md','docs/evidence/phase-5/report.md'],'HEAD:claude/p5-path-merge',g.runner,expected_head=H)
head=g.git(R,'rev-parse','HEAD')
path=A/'current-v7.json'
value=json.loads(path.read_text())
value.update(p5_root_head=head,p5_measured_cause_static={'head':H,'exit':0,'B':42,'A':[],'archive_sha256':archive['sha256'],'frozen_removed':True},p5_measured_cause_review={'head':H,'sha256':digest,'status':'CLOSED0_SOURCE_REVIEW_ONLY'},p5_measured_cause_runs={'head':H,'state':'CLAIMED_NOT_STARTED','labels':['DIAG-P5-FIX-22efb1-'+suffix for suffix in ('NEW4','B','NB')]},updated_utc=datetime.now(timezone.utc).isoformat())
path.write_text(json.dumps(value,indent=2)+'\n')
(C/'.cache/p5-closure-20261123/record_measured_cause_static_20261125.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps({'head':head,'source':H,'review_sha256':digest,'phase_acceptance':False}))
