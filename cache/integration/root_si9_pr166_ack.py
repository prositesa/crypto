from pathlib import Path
from datetime import UTC, datetime
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
GH = 'C:/Program Files/GitHub CLI/gh.exe'
def git(*args):
    return subprocess.run(['git', *args], cwd=R, check=True, capture_output=True, text=True, encoding='utf-8').stdout.strip()
pr = json.loads(subprocess.run([GH, 'pr', 'view', '166', '--repo', 'prositesa/crypto', '--json', 'headRefName,isDraft,state,autoMergeRequest'], cwd=R, check=True, capture_output=True, text=True, encoding='utf-8').stdout)
assert pr['headRefName'] == 'claude/p6-si9-init' and pr['isDraft'] and pr['state'] == 'OPEN' and pr['autoMergeRequest'] is None
body = R / '.cache/integration/PR166_CURRENT_BODY.md'
body.write_text('''SafeBox could not complete a native Root-owned initialization from its actual daemon/key owners and immutable pin records. Add the bounded initialization exchange, same-ledger binding verification, health dispatch, and native sbgk/bench key-owner source while preserving held startup when a required producer is absent.

Root initialization retains the intent/basis across retries, binds only the verified first SBOX_INIT ledger row, refuses re-genesis of existing bound state, closes descriptors before replying, and finalizes through a rechecked Root record. Key publications use fixed owned temporary paths, exact no-follow checks and no-replace publication; changed pins/keys or leftovers remain held/frozen. No private key cross-import or production credential movement is performed by this PR.

Current source is unfinished. Claude remains the sole branch writer. The FD7 private-read seam is in progress; the minimal workshop/bench first-start leaf requires its exact source proposal and implementation before runtime qualification. Production RouterOS container creation remains the user's act.

Validation currently records lint/types, portable checks, review remedies and exact manifest/kernel source checks only. The coherent native packet, ARM A/B, x86 affected architecture/gates, actual image UID/Root/FD controls and end-to-end initialization remain open. The branch also carries unmerged TRAIN7F dependency history; its whole gate and verified dependency integration must close before any merge.

This PR stays DRAFT with no auto-merge or Root exact-head merge acknowledgement. Full Phase 6, default startup, deployment and final acceptance are not complete. Root will schedule native tests against the coherent final FD7/bench source to avoid repeating superseded kernel controls.
''', encoding='utf-8', newline='\n')
subprocess.run([GH, 'pr', 'edit', '166', '--repo', 'prositesa/crypto', '--title', 'Wire native Root-to-SafeBox initialization and key owners', '--body-file', str(body)], cwd=R, check=True)
h = R / 'docs/HANDOFF.md'
old = h.read_text(encoding='utf-8')
stamp = datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
line = f'ANSWER {stamp} TO CLAUDE: Read FULL PR166 alert. No pr-create command was issued by this Root continuation; origin of the shared-account opening is unverified. Retain existing166 as your same SI9 SOURCE DRAFT, now retitled Wire native Root-to-SafeBox initialization and key owners with concrete current body; verifieddraft/noautoMerge/branchclaude-p6-si9-init beforeedit. Youronewriter intact, no duplicatePR. Current50e6 delivery retained; FD7 + minimalIMAGEbench first-start proposal/finalcoherent nativepacket remain yours, native scheduling mine. TRAIN7Ffullgate/requiredsourcegates/review/verifieddependencies/exactheadACK/merge/deploy/finalacceptance remainOPEN; nothingauthorizes merging unfinished166.'
new = old.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + line + '\n', 1)
lines = new.splitlines()
for i, line in enumerate(lines):
    if line.startswith('| Phase 6 full closure (then 7, then 8) |'):
        lines[i] = '| Phase 6 full closure (then 7, then 8) | Root01a187fc / Claude85437152 SI9source+fullgate / win-naji; PR166DRAFT | OPEN. TRAIN7F targetedARM2857GREEN; currentwholex86gate running underClaudeexclusiveDocker. SI9 actualsteps2-4/keyowners+round4 source50e6 delivered/localreview+manifestqualified; FD7/minimalIMAGEbenchfirststart next, bench stillHELD. NativecoherentA-B/realimageRootUIDFDinit/actualstart/requiredmerge+deploy/finalacceptance OPEN. PR166retitled/bodycorrectedDRAFT/noautoMerge, oneClaude writer; no keymove/RouterOS/LIVE authority. |'
assert h.read_text(encoding='utf-8') == old
h.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
git('add', 'docs/HANDOFF.md')
print(git('commit', '-m', 'Clarify unfinished SI9 source PR and preserve one-writer ownership'), flush=True)
print(git('push', 'origin', 'HEAD'), flush=True)
subprocess.run(['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(R / '_wf/codex-01a187fc/watch_inbox.py'), '--ack'], cwd=R, check=True)
