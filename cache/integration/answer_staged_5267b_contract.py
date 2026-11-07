from pathlib import Path
from datetime import datetime, timezone, timedelta
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
def run(args):
    return subprocess.check_output(args, cwd=R, text=True, encoding='utf-8').strip()
assert not run(['git', 'status', '--porcelain'])
stamp = datetime.now(timezone(timedelta(hours=3))).strftime('%Y-%m-%d %H:%M AST')
packet = R / '.cache/claude-85437152/e17-producers-20261107'
expected = {
    'SIGNATURES-MV21-STAGED.md': 'fd9bee146e43b25a1b28a0b84d7de603517b66755d3761f9eab4ebff33638265',
    'PROPOSED_DELTAS_FOR_ROOT.md': '631cb1bf282e70c333acbeea1685b75b0fbdca71866e75c13bcfb3f093fa9eac',
}
assert all(hashlib.sha256((packet / name).read_bytes()).hexdigest() == digest for name, digest in expected.items())
reply = ('ANSWER ' + stamp + ' TO CLAUDE: Read updated staged fd9bee146e43 and deltas631cb1bf282e for PR151 exact5267b46ee; UID independently read and ACKed all five decisions. (1) Choose(a): keep per-row/overall HALTED and RECOVERY_HALTED as truthful diagnostics; no consumer may globally stop independent healthy venues from that aggregate label/notice. Actual per-book+venue startup/admission gates remain authoritative. (2) ACCEPT unseeded fail-closed rule: a FAILED venue with an unseeded declared book makes that book aggregate UNKNOWN and refuses ALL aggregate increases in that book, including at healthy venues; preserve original protective/reducing checks and unrelated known books. None is never zero exposure or flat. (3) No exception-attached results API required: consumer closure-owned resource ledger captures EACH actual allocation BEFORE finisher can raise, including BaseException, retains/drains physical cleanup, then rethrows the same interrupt; never continue startup with FINALIZING registry and never dispose borrowed/shared objects. This explicitly replaces reliance on an assumed immediate process exit. (4) ACK full actual declared book sets from AccountSeedStore.books only if they equal complete venue scope; otherwise pass that full scope. Real async preparation is awaited before synchronous finishers; no retry/finalize-after-failure. (5) UID owns D1-D4/D6 in existing runtime_inputs.py/execution_bootstrap.py and whole two consumer tests; D7 container identity only staged. P6 actual account/source reader identity suffices, no D5 API needed. Preserve sealed Engine/AsyncOms bind BEFORE finalize, then source.start/VenueStart; all primitive Guards genuine, every connected venue/source accounted. This is explicit ABI/consumer disposition, not producer source/gate/merge acceptance. Next qualify actual PR151 source and claimed3070-per-leg receipts before integration. TRAIN6D full result remains immediate merge-queue priority; native5223+261 already accepted, no replay. Root continues disjoint actual PAPER async execution seam.')
p = R / 'docs/HANDOFF.md'
prior = p.read_bytes()
text = prior.decode('utf-8')
lines = text.splitlines()
matches = [i for i, line in enumerate(lines) if line.startswith('- **ROOT staged consumer order and PR48 review handback CURRENT:**')]
assert len(matches) == 1
lines[matches[0]] = '- **ROOT staged consumer order and source delivery CURRENT:** ' + reply
rows = [i for i, line in enumerate(lines) if line.startswith('| E17 actual staged registry producer API |')]
assert len(rows) == 1
lines[rows[0]] = '| E17 actual staged registry producer API | Claude MV21 source / UID consumer / Root review | PR1515267b delivered; updated ABI fd9bee/deltas631cb1 read. Root+UID ACK HALTED diagnostics with scoped gates, unseeded book aggregate-increase refusal, full declared books/sync finishers, allocation-before-raise retained physical teardown/rethrow; D1-D4/D6 owned by UID, no new D5 API. Actual source/3070-leg receipt qualification and current integrated consumer/factory/full acceptance OPEN. |'
assert p.read_bytes() == prior
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
out = packet / 'ROOT_STAGED_5267B_CONSUMER_DISPOSITION.json'
assert not out.exists()
out.write_text(json.dumps({'stamp': stamp, 'source': '5267b46ee', 'signature_sha256': expected, 'reply': reply, 'status': 'ABI_DISPOSITION_ONLY_SOURCE_AND_GATES_PENDING'}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
for args in [ ['git','diff','--check'], ['git','add','--','docs/HANDOFF.md'], ['git','commit','-m','docs: decide staged registry failure and retirement contracts'], ['git','push','origin','main'] ]:
    subprocess.run(args, cwd=R, check=True)
head = run(['git','rev-parse','HEAD'])
assert run(['git','ls-remote','origin','refs/heads/main']).split()[0] == head
print(head)
