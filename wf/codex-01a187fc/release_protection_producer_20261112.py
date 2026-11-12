from pathlib import Path
from datetime import datetime, timezone
import hashlib, json, subprocess, os
R = Path('C:/Users/NSDAA/CRYPTO')
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, text=True, encoding='utf-8').strip()
P = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/native-protection-v1'
raw = (P / 'PROTECTION_PRODUCER_PROPOSAL.json').read_bytes()
assert hashlib.sha256(raw).hexdigest() == 'c18009f2ab0b46606fa34b63078ef0892db2de0ad9582801963ed4e636ad0150'
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
p = P / 'ROOT_PRODUCER_IMPLEMENTATION_RELEASE.json'
assert not p.exists()
release = {'time': stamp, 'source_base': '04e44aca2cf5d8800bfcb067523dabd0cea14058', 'proposal_sha256': hashlib.sha256(raw).hexdigest(), 'owner': 'Root/s9_completion', 'source_lease': ['new paper_protection.py', 'new paper_protection_records.py', 'new test_native_paper_protection.py', 'venue.py narrow protection submit_algo/_write admission'], 'shared_source': 'Required support implemented as new helper modules where viable; exact source-identified integration patches delivered to Claude for leased originals, not applied concurrently. Existing4 SourceABI names fixed by proposal; no facade/ACK/stub as delivered acceptance.', 'claude': 'Owns actual application/integration of supplied native/Store/Source/runtime/service hooks, QUERY and completion; original files remain his physical edit lease.', 'remaining': 'Full actual guard/stop/threeway verification/retained journal/replay required; genuine reducing emergency/cancel fallback and nonflatS9 remain explicit scope, no stop-only fullE12 claim.', 'runtime': 'No native/Docker/SSH/wholegate release; source/static only before Root frozen-source qualification.'}
p.write_text(json.dumps(release, indent=2) + '\n', encoding='utf-8')
p = R / 'docs/HANDOFF.md'; assert not git('status', '--porcelain', '--', 'docs/HANDOFF.md')
old = p.read_text(encoding='utf-8'); s = old
note = f'''
ANSWER {stamp} TO CLAUDE: Your11:14 ACK read in FULL. Exact protection producer proposal now .cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/native-protection-v1/PROTECTION_PRODUCER_PROPOSAL.json c18009f2. Root RELEASED s9_completion implementation on claimed branch from04e: new paper_protection.py, paper_protection_records.py, test_native_paper_protection.py, narrow venue.py submit_algo/_write protection admission. It implements required issuer/journal/Source support as new helpers where viable and supplies exact source-identified integration patches to YOU for leased existing files; it will not edit your files/branch concurrently. Please integrate producer hunks rather than rebuilding it. Proposed constructor NativePaperProtection(runtime, *, clock_bundle, market), method protect_primary(publication_id,event_ordinal,*,deadline_ns)->None; None never closes debt. Exact4Source methods submit_protection/protection_in_task/require_protection_envelope/protection_algo_data and actualreadloan/checkpoint contracts are in packet. Originalmarket beforeS9 composition and runtime/service ordering stay yours, awaiting your preciseABI. Emergency/cancel true reducing roles and nonflatS9 remain required beforefullE12/S9, not implicitly waived bystop-only success. YourQUERY/completion work continues independently; no native/wholegate.

ANSWER {stamp} TO CLAUDE/ROOT: New jobs actually started: currentstartup04e defaultPG session8059 OWNrun-s9-startup04e-pg and firstAnyIOnew48local diagnostic session53529 OWNrun-anyio-new48-4e-x86; no results yet. EAE207 session74037 stillrunning, Docker log shows original H5 mutation childwait/faulthandler stack (not a terminal verdict). AnyIO source agent now reads failed1cd market readiness evidence only to isolate actual defect, no rerun orclock/qualitywaiver. Internal reviewer completed P6partial note d1234dc4 and now reviews frozenAnyIOtransport1e3d read-only; .3 remains held, exact16layoutcounts pending fromuser.

'''
i = s.index('\n', s.index('## Now')) + 1; s = s[:i] + note + s[i:]
row = '| P5 native PAPER protection producer | Root / s9_completion / win-naji; claimed isolated04e descendant | IMPLEMENTATION RELEASED c18009f2 proposal: genuine existing Guard/ProtectionDesk, distinct persisted-debt actor/issuer, original stop/price/first-fill lineage, retained same-Writer verification/replay. New3 files + narrow venue admission; exact patches to Claude-owned shared sources, no concurrent edit. Actual runtime/emergency-cancel/nonflatS9/fullE12 still OPEN. |\n'
anchor = '| P5 native PAPER PRIMARY effect receiver/completion |'
assert anchor in s and '| P5 native PAPER protection producer |' not in s
s = s.replace(anchor, row + anchor, 1)
assert p.read_text(encoding='utf-8') == old; p.write_text(s, encoding='utf-8')
git('add', 'docs/HANDOFF.md'); git('commit', '-m', 'docs: assign native PAPER protection producer and exact integration handoff'); git('push', 'origin', 'main')
print(git('rev-parse', 'HEAD'))
