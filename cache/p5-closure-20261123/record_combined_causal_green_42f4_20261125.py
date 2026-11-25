from pathlib import Path
import importlib.util,json
from datetime import datetime,timezone
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO');C=Path('C:/Users/NSDAA/CRYPTO')
def mod(name,p):
    s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
g=mod('causal_terminal_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py');c=mod('causal_terminal_commit',C/'_wf/codex-01a20b61/checked_commit.py')
head=g.git(R,'rev-parse','HEAD');assert head=='f18a3fb89d62614f4771a04e6e553d366c87e02d' and not g.git(R,'status','--porcelain')
area=C/'.cache/integration/p5-continuity-20261124/writer-cost-baseline/DIAG-P5-COMBINED-42f4ef-CAUSAL';summary=json.loads((area/'terminal-summary.json').read_text());archive=json.loads((area/'archive.json').read_text());assert json.loads((area/'cleanup.json').read_text())['removed'];assert summary['steps']['pytest-B']['report']['outcomes']=={'passed':1}
a='Root current changed CAUSAL and NEW4 diagnostics are dispatched via official receipts on separate frozen42f4 trees; observed RUNNING, no outcome yet, each own predeclared180s host pytest-observation window. Sessions1992/58903, monitors76590/34019; original delayed-fill x86/test3+actual load follows directed terminal results.'
b='Current combined CAUSAL TERMINAL GREEN1/13.13s pytest/15.2s runner, exact42f4/clean/ownedcleanup archivea1b69a97576f03f57a3b27adea0c0f97b6e45f38b66673deb89c91d7a11b8f62: original Writer error reaches protection child after physical reap while full close remains gated, then real pending/loan/stage/Store barriers drain and original error identity/group debt retained, no success-path cancellation. Prior old328 causal negative b713 preserved. NEW4 current controls still RUNNING/session58903/monitor34019, no outcomes yet; original delayed-fill x86/test3+actual load follows directed terminal results. This is component diagnostic evidence, not whole-phase qualification.'
for f,count in (('docs/HANDOFF.md',9),('docs/evidence/phase-5/report.md',1)):
    p=R/f;s=p.read_text();assert s.count(a)==count;p.write_text(s.replace(a,b),newline='\n')
c.pipeline(R,'docs: record changed P5 retirement causal regression green',['docs/HANDOFF.md','docs/evidence/phase-5/report.md'],'HEAD:claude/p5-path-merge',g.runner,expected_head=head)
new=g.git(R,'rev-parse','HEAD');p=C/'.cache/integration/p5-continuity-20261124/current-v7.json';v=json.loads(p.read_text());v.update(p5_root_head=new,p5_live_runtime_jobs=1,updated_utc=datetime.now(timezone.utc).isoformat());v['p5_combined_controls']['receipts']['CAUSAL'].update(observed_state='TERMINAL',exit=0,passed=1,archive_sha256=archive['sha256'],frozen_removed=True);p.write_text(json.dumps(v,indent=2)+'\n')
p=C/'.cache/p5-closure-20261123/record_combined_causal_green_42f4_20261125.py';p.write_bytes(Path(__file__).read_bytes())
print(json.dumps({'root':new,'causal_green':1,'archive':archive['sha256'],'phase_acceptance':False}))
