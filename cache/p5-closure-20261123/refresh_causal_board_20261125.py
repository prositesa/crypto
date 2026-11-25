from pathlib import Path
import importlib.util
import json

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
def module(name, path):
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
g=module('causal_board_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py')
c=module('causal_board_commit',C/'_wf/codex-01a20b61/checked_commit.py')
before=g.git(R,'rev-parse','HEAD')
assert before=='5493ca5ebc517b9da4ddb30eef6e8e59b9c76920' and not g.git(R,'status','--porcelain')
replacements={
 '- **P5-PR216-CURRENT-MAIN-DOC-UNION-':'- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Draft PR216 current code d62a9264/product b2dcca. Static/source review GREEN; all current diagnostics terminal RED/archived/owned cleanup. Final integration with main, full gates, merge/release/deploy OPEN.\n',
 '- **P5-SYSTEM-SOURCE-REUSE-CURRENT-':'- **P5-SYSTEM-SOURCE-REUSE-CURRENT-20261124:** Earlier bounded SYSTEM controls retained on original scope. Current NEW4 RED4 first refuses at execution preconditions with already NO_TRADE/DISCONNECTED quality. Source-derived quiet fixture lifecycle is next bounded repair, not a TTL change.\n',
 '| Phase5 full closure |':'| Phase5 full closure | Root Codex01a20925 / NAJI | Current d62/product b2; all18 OPEN. Three diagnostics terminal RED, archived/owned cleanup. SourceReuse CACHE quiet-peer fixture repair and Core CACHE existing Retained pure-work scope, disjoint paths. Actual evidence and complete gates in Current P5 source. |\n',
 '| P5-FILL-PROTECTION-20261124 |':'| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / NAJI | Original real5s/6s held. d62 x86/native RED; instrumented retained encode6 measured, Writer profile UNKNOWN/assertion and native origin UNREACHED. Core bounded repair pending Root exact ACK/gates. |\n',
 '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |':'| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / NAJI | Existing physical retirement GREEN held. Core CACHE RETAINED-PURE-REPEAT: open existing financial_job_scope around synchronous NativePaperBackend.publish, preserve all real checks/Writer scopes/finally; no result cache. Exact candidate/static/Root ACK pending. |\n',
 '| P5-JOURNAL-OWN-FULL-LATENCY-CACHE |':'| P5-JOURNAL-OWN-FULL-LATENCY-CACHE | Root Codex01a20925 / NAJI | SourceReuse CACHE SOURCE-QUALITY-FIRST-REFUSAL: real controlled fixture deliberately quiets peer before yielding; REST refresh does not feed mark/book stream. Reuse real live-peer helper in original primary scenario, keep assertions and separate functional action-budget contract. Exact candidate/static/Root ACK pending. |\n',
}
path=R/'docs/HANDOFF.md'
lines=path.read_text().splitlines(keepends=True)
for prefix,replacement in replacements.items():
    index,=[i for i,line in enumerate(lines) if line.startswith(prefix)]
    lines[index]=replacement
path.write_text(''.join(lines),newline='\n')
c.pipeline(R,'docs: keep current causal work board concise and consistent',['docs/HANDOFF.md'],'HEAD:claude/p5-path-merge',g.runner,expected_head=before)
head=g.git(R,'rev-parse','HEAD')
path=C/'.cache/integration/p5-continuity-20261124/current-v7.json'
value=json.loads(path.read_text())
value['p5_root_head']=head
value['p5_next_code_proposals'].update(quality_design='Existing controlled fixture deliberately quiet; resume actual live peer, do not change real freshness',retained_design='Existing financial_job_scope around synchronous NativePaperBackend.publish; pure encoding only; all real checks remain')
path.write_text(json.dumps(value,indent=2)+'\n')
print(json.dumps({'head':head,'phase_acceptance':False}))
