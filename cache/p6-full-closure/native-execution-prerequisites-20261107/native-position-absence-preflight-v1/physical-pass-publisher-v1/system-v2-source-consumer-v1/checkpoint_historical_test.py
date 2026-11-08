from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q = Path(__file__).parent
proof = json.loads((Q / 'HISTORICAL_CAUSAL_TEST_SOURCE_PROOF.json').read_text(encoding='utf-8'))
assert proof['whole_old_module_AST_exact_after_removing_only_appended_test']
assert proof['all_product_src_bytes_unchanged_by_git_diff']
assert hashlib.sha256((W / proof['test_file']).read_bytes()).hexdigest() == proof['new_sha256']
HF = W / 'docs/HANDOFF.md'
text = HF.read_text(encoding='utf-8')
state = ('SOURCE_WIP / TESTONLY coherent checkpoint: product7f/adbe/schema11 +oldphysicaltest799/d916 unchanged; actual NONE1+schema11+fault2=14 distinct boundedPASS retained, not wholeSource. '
         'Root RELEASE historical causal proposal0da872; claim ed5b30d3e pushed beforecode +normalSync86296terminalLOCK_HELD/nooverride. '
         'APPENDED ONE test_actual_source_close_adopts_system_fills_from_two_physical_full_intervals_once; test9235fcbb/113newasserts, SOURCE_PROOFef45e1b7 independentlywholeoldmodule ASTexact/removingnewcase +allproductsrc unchanged. '
         'Original genuine history/firstCover/DeskSYSTEM/TX2uncertainty, coherent partial/nonflat originalfinancialFULL then same-system finalflat completepacket; old+newfill physicalcauses/originalFSM/reception/deadline/lock/one-money oracles. '
         'FullconfigRuff/format/mypy1GREEN; barePython/tooling/style/narrowing/proof preparation failures retained separately, no test/nativefailure inferred; ownunnumbered lockedvenv lesson. Original30s/guards/B2/full5/Domain/OMS/Protection untouched, no API/cache/codec/newpermission. '
         'NEXT freeze clean +currentdefaultPG and Root ONE source-test review beforeRoot-only native newONE; no ownnative/no14replay. '
         'UID ENTRY integratedsourcec1/b85 CLOSED0_SOURCE3f98cf6a/static171 butall31nativeUNRUN/actor/readdeadline/preplanrefresh/ADD debtsOPEN; Gap36a source review358affaccepted, nativeRootowned. '
         'Historical producer/default/metadata16/currentaffectedunion/STREAMbootUnknown/fullgates/merge/release/phase5+6OPEN.')
prefixes = [
    'SOURCE SYSTEM V2 CONSUMER CURRENT / recon_takeover / Root01a187fc / win-naji SAME156:',
    '- **P5 E13/E17 native reconciliation runtime CURRENT:**',
    '| P5 E13/E17 native reconciliation runtime | recon_takeover / Root01a187fc / win-naji SAME156 |',
]
lines = text.splitlines(keepends=True)
for prefix in prefixes:
    matches = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(matches) == 1
    lines[matches[0]] = prefix + ' ' + state + (' |' if prefix.startswith('|') else '') + '\n'
HF.write_text(''.join(lines), encoding='utf-8', newline='\n')
subprocess.run(['git', 'diff', '--check'], cwd=W, check=True)
subprocess.run(['git', 'add', '--', proof['test_file'], 'AGENTS.md', 'docs/HANDOFF.md'], cwd=W, check=True)
subprocess.run(['git', 'commit', '-m', 'Add genuine two-FULL SYSTEM close causal control'], cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W).strip()
subprocess.run(['git', 'push', 'origin', 'codex/p5-native-reconciliation-runtime'], cwd=W, check=True)
out = {
    'head': head, 'tree': subprocess.check_output(['git', 'rev-parse', 'HEAD^{tree}'], cwd=W).decode().strip(),
    'test_sha256': proof['new_sha256'], 'source_proof_sha256': hashlib.sha256((Q / 'HISTORICAL_CAUSAL_TEST_SOURCE_PROOF.json').read_bytes()).hexdigest(),
    'selector': proof['literal_selector'], 'native': 'NEW_ONE_UNRUN', 'current_default_pg': 'NEXT',
}
(Q / 'HISTORICAL_CAUSAL_TEST_FROZEN.json').write_text(json.dumps(out, indent=2) + '\n', encoding='utf-8')
print(json.dumps(out, indent=2))
