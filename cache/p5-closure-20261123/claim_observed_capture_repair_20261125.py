from datetime import datetime, timezone
from pathlib import Path
import importlib.util
import json

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
BEFORE = '7995c3333609a2897b4dedadbe457a0deb5daf31'

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

g = module('observed_claim_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('observed_claim_commit', C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(R, 'rev-parse', 'HEAD') == BEFORE and not g.git(R, 'status', '--porcelain')
p = R / 'docs/HANDOFF.md'
raw = p.read_bytes()
rows = raw.decode('utf-8').splitlines(keepends=True)
prefix = '| P5-JOURNAL-OWN-FULL-LATENCY-CACHE |'
index, = [i for i, row in enumerate(rows) if row.startswith(prefix)]
rows[index] = '| P5-JOURNAL-OWN-FULL-LATENCY-CACHE | Root Codex01a20925 / win-naji; SourceReuse CACHE author | Claim only paper_financial_source.py and tests/unit/service/test_native_paper_primary_observed.py for measured repeated primary-observation capture. Remove canceled own-DATA recapture comparison only if full source proof preserves real task/repository/actor/root/machine/deadline/reception checks and initial boundary validation. No Store edits, caches, profiler or deadline lift. Root tracked adoption/runs. |\n'
decision = ('- **P5-CAUSAL-QUERY-CHECKPOINT-PAIR-20261125 / ROOT DESIGN ACK:** Join actual durable QUERY and exact protection checkpoint in either arrival order. If Q is absent, retain unresolved all-effects debt without fabricated/partial completion. Later original QUERY may use the independently validated latest historical checkpoint for the same debt/publication/ordinal/Saved, strictly earlier in outbox and audit; no older-cover fallback. Keep original same-FULL completion/audit, real execution, consumption, currentness, recovery and quantity checks. Core sole two-Store/checkpoint-test CACHE author; no Source edit needed by current lifecycle inspection.\n\n'
            '- **P5-OBSERVED-CAPTURE-REPAIR-20261125 / ROOT CLAIM:** Native observed commit2.3097s includes Writer operation1.1123s/CPU.8815s; existing retained profiler attributes repeated observation recapture/encode work. PFS check_primary_observed_capture rechecks live owner/root/machine, then rebuilds captured in-process DATA for ORIGINAL_CAPTURE_DATA_CHANGED. Under SIMPLIFY-SELF-TAMPER-FENCES, SourceReuse may remove only that canceled own-DATA comparison after proving no real boundary/lifecycle/currentness predicate is lost. CACHE-only PFS and primary-observed test lease; no runtime until Root adoption. No performance gain or native pass claimed.\n\n')
anchor, = [i for i, row in enumerate(rows) if row.startswith('- **P5-SYSTEM-SOURCE-REUSE-CURRENT-')]
rows[anchor:anchor] = [decision]
assert p.read_bytes() == raw
p.write_text(''.join(rows), encoding='utf-8', newline='\n')
p = R / 'docs/evidence/phase-5/report.md'
raw = p.read_bytes()
rows = raw.decode('utf-8').splitlines(keepends=True)
index, = [i for i, row in enumerate(rows) if row.startswith('Current checkpoint (2026-11-24):')]
rows[index] = rows[index].rstrip() + ' Root named design P5-CAUSAL-QUERY-CHECKPOINT-PAIR-20261125 preserves exact durable two-evidence chronology. Disjoint SourceReuse CACHE lease PFS+primary-observed test targets only canceled own-DATA recapture after measured CPU attribution; all real live checks remain required. No new source adopted or runtime result.\n'
assert p.read_bytes() == raw
p.write_text(''.join(rows), encoding='utf-8', newline='\n')
c.pipeline(R, 'docs: claim measured observation recapture and causal completion repair', ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md'], 'HEAD:claude/p5-path-merge', g.runner, expected_head=BEFORE)
head = g.git(R, 'rev-parse', 'HEAD')
p = C / '.cache/integration/p5-continuity-20261124/current-v7.json'
value = json.loads(p.read_text())
assert value['p5_root_head'] == BEFORE
value.update(p5_root_head=head, updated_utc=datetime.now(timezone.utc).isoformat(), p5_observed_capture_repair_claim=dict(owner='SourceReuse CACHE author; Root integration', source='src/trader/sys/service/paper_financial_source.py', test='tests/unit/service/test_native_paper_primary_observed.py', state='CLAIMED_NO_SOURCE_ADOPTION', decision='SIMPLIFY-SELF-TAMPER-FENCES-20261119'))
p.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
(C / '.cache/p5-closure-20261123' / Path(__file__).name).write_bytes(Path(__file__).read_bytes())
print(json.dumps(dict(head=head, phase_acceptance=False)))
