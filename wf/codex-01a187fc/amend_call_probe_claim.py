from pathlib import Path
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
F = R / '.claude/worktrees/p5-quality-copy-baseline'
entry = 'ANSWER 2026-11-10 14:50 UTC TO ROOT: Source-read measured existing _OriginalHttpObservation alreadyprovides3Codecall-onlyPY_START/PY_RETURN mask5/global0/noLINE/noframecostbranch and reports INCLUSIVE_PREFIX_OVERHEAD_UNQUALIFIED. RootREUSES thatactualmechanism, no newcounter/framework/mask7 implementation. SAMEfailure-specificprobe lease existingtest_native_paper_market_refresh.py: permit EXACT2observationplumbingnodes inoriginaltest (keyword-only _observe_call_cost=False default andFalse→thatarg) +ONEnewdiagnostic wrapper callingoriginal withTrue; originalscenario/assertions/61peers/clock/deadlines/data/financialbody otherwiseliteralheld, existingobservermodule+Source4+quality22 unchanged676. Qualify sourceinverse/defaultpytestparameter behavior/currentfrozenPAGE7guard, STATIC thenONLYnewcall-costdiagnostic nativecase. Recordall14masks/COST3=5/observerenabledTrue/prefixoverheadUNQUALIFIED, no hiddenCOST-OFF or exclusive/causal/performanceclaim frominclusiveparent+childtotals. Existing500ms deadline cleanup subject remainsUIDdisjoint. Current full5/6OPEN.\n'
for w, branch in [(F, 'codex/p5-quality-copy-baseline'), (R, 'main')]:
    hf = w / 'docs/HANDOFF.md'
    raw = hf.read_bytes()
    lines = raw.decode('utf-8').replace('\r\n', '\n').splitlines(keepends=True)
    hits = [i for i, line in enumerate(lines) if line.startswith('ANSWER ') and 'RootCLAIMS failure-specific boundedcall-cost probe ONLYexisting' in line]
    assert len(hits) == 1
    old = lines[hits[0]]
    # Preserve the independent UID assignment and current ownership in the revised claim.
    suffix = old[old.index('IndependentUIDclaims'):]
    lines[hits[0]] = entry.rstrip() + ' ' + suffix
    assert hf.read_bytes() == raw
    hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
    for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Reuse existing call-only cost observer for bounded paper diagnosis'], ['push', 'origin', branch]]:
        subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=w, env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'), check=True)
