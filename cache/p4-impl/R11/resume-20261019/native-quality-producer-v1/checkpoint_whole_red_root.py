"""Preserve completed RED gate and the exact continuation in existing shared files."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import re
import subprocess
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda b: hashlib.sha256(b).hexdigest()
load = lambda p: json.loads(p.read_bytes())
reviews = {
    'whole-root-completed-audit.json': '5d0a3c29fbc902d76908016f174df4f7e984c3b3c9b878e371edd4c9391ccf90',
    'whole-independent-completed-RED-audit-r11-v3.json': '5b71be3793505d54e403a3674be485f182ad27cbc336cced78b0c611fc47c54b',
}
for name, digest in reviews.items():
    assert sha((here / name).read_bytes()) == digest
    assert load(here / name)['acceptance_eligible'] is False
freeze = load(here / 'whole-before.json')
pins = freeze['pins']
assert len(pins) == 971
assert all(sha((root / name).read_bytes()) == digest for name, digest in pins.items())
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
assert all(sha(Path(name).read_bytes()) == digest for name, digest in freeze['shared_memory_pins'].items())
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root).decode().strip() == freeze['head']
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=root).strip()
stamp = datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=3))).strftime('%Y-%m-%d %H:%M')
note = f'''
- {stamp} Riyadh SAME win-naji/Codex01a16039 ACTIVE parallel continuation.
  Nativequality WHOLE R11-NATIVE-QUALITY/run0001 TERMINAL RED/exit1 at published
  main64699be8/source971/SAME2/snapshot9720skipped. EACH A/B24241PASS,9FAIL,
  3knowncollect,115knownskip,0deselect: exactly FOUR new failures per leg,
  not forecast24245PASS. lint-imports exit1: publisher and risk.market_source
  newly imported admin.ctl.market_source (including TYPE_CHECKING), breaking
  AR-R-01/AR-D-01/AR-D-08/AR-P-04; 11 _NativeFrozenPorts method docs absent.
  Prior focused77 and source reviews missed these architecture checks. Raw RED
  immutable: hostd19bdee5; root5d0a3c29 + independent5b71be37 CLOSED with all
  actual971/SAME2/hashonly-appsetting972/head/status exact BEFORE this checkpoint.
  Original5pytestFAIL+3collect/115skip/6mypy/ledger0e2b8548/baseline41f3dfa9
  retained exactly; NO new waiver/threshold/test relaxation. Quality component
  NOT accepted. Original guardwhole0002 acceptance24169/EACH remains historical.
  Existing SAME R11 root claim continues: parallel CACHE-only design of downward
  held L0 native bridge/lease wiring to remove ALL reverse imports without
  dynamic-import disguise or donor callbacks under root CAS; add original11docs.
  NEXT close independent repair design, pin exact candidate/scope, publish claim,
  meaningful focused architecture+native checks, then a fresh ordinary whole.
  No actual production edit authorized by this checkpoint before that scope.
  Canonical grounding/context CACHE33 root26414bc7+peer01abc8ea CLOSED: 12family
  smoke only, not138; production16L0 pure. NEW5 actual preparation cache31/base26
  contains rawexact test-only dispatchfixture, two canonicalL0 modules and tests;
  packetceb56b9d/statics3/freshproduction0tests/inverseAST46functions146asserts,
  independent peer pending. No actualNEW5/138/app B6-B8/journal integration yet.
  UTC chronology rootb224aff8+peerae1882a7 CLOSED read-only negative finding:
  U+offset and u_after do not in general enclose UTC(M1), even continuous
  no-step source-valid brackets. Current UTC-dependent native refusal stays;
  no restamp/delta/midpoint/newclockauthority or readiness change.
  Funding source read+officialdocs8fb7c1d9: present mark funding cannot be copied
  into predicted+last. CM funding history-only contract556087fd is DRAFT9 paths,
  publicfetch, one original weight1 GET, original bodycap/budget, request+rows
  no invented bodyhash/asof; no code/tests/network/API/account calls or native
  FundingSample authority. UM special-rate/shared5min budget unresolved.
  Selected publication3feacbcd CLOSED124/124 rawexact at64699 of selected closed
  quality/reader evidence plus existingmain/HF/SAME2; no allcache claim. New
  wholeRED/canonical/UTC/funding evidence requires normal sync aftercheckpoint.
  FullR11/69/effective18P/evaluate-recheck/nonflat/durableorders/protection/
  economics INCOMPLETE. Vaultreader70/cohort74/precall63 remain CACHE-only.
  V6FAILED/installedfalse/causeUNKNOWN, SSHreturned; no retry/tuning/routerdeploy/
  mail/model/paid/reset action. Same main/project/SAME2, no new userdecision.
'''.encode()
backup = here / 'whole-red-checkpoint-preimages'
backup.mkdir(exist_ok=False)
changes = {}
hf = root / 'docs/HANDOFF.md'
old = hf.read_bytes()
(backup / 'HANDOFF.md').write_bytes(old)
marker = b'## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)'
assert old.count(marker) == 1
at = old.index(b'\n', old.index(marker)) + 1
new = old[:at] + note + old[at:]
lines = new.split(b'\n')
matches = [i for i, line in enumerate(lines) if line.startswith(b'| P4 chunk B (R8-R14')]
assert len(matches) == 1
i = matches[0]
parts = lines[i].split(b' | ')
assert len(parts) == 3
ending = b'\r' if lines[i].endswith(b'\r') else b''
lines[i] = b' | '.join(parts[:2]) + b' | ACTIVE SAME R11 root01a16039/win-naji. Nativequality whole0001 RED24241PASS/9FAIL/3collect/115skip EACH; NEW4 architecture/docs, root5d0a3c29+peer5b71be37 CLOSED. Cache-only downward-held-port repair design NEXT, exact actual scope still pending. Guardwhole0002 accepted24169/EACH originaldebt. CanonicalNEW5 preparation cache-only; fullR11/69/18P/ENTRY/economics INCOMPLETE. |' + ending
new = b'\n'.join(lines)
assert hf.read_bytes() == old
hf.write_bytes(new)
changes['docs/HANDOFF.md'] = {'before': sha(old), 'after': sha(new)}
index = memory / 'MEMORY.md'
old = index.read_bytes()
(backup / 'MEMORY.md').write_bytes(old)
end = old.index(b'\n')
ending = old[:end][len(old[:end].rstrip(b'\r')):] + b'\n'
new = b'- [AI trader desktop app](project_ai-trader-desktop.md) - SAME R11 nativequality WHOLE RED/new4 architecture-docs; root+peer CLOSED; held-L0 repair next; canonicalNEW5/cache, UTC countermodel; fullR11 incomplete; v6FAILED/causeUNKNOWN (2026-10-22)' + ending + old[end + 1:]
assert index.read_bytes() == old
index.write_bytes(new)
changes[str(index)] = {'before': sha(old), 'after': sha(new)}
topic = memory / 'project_ai-trader-desktop.md'
old = topic.read_bytes()
(backup / 'project_ai-trader-desktop.md').write_bytes(old)
front = list(re.finditer(rb'(?m)^---\r*$', old))
assert len(front) >= 2 and front[0].start() == 0
end = old.index(b'\n', front[1].end()) + 1
short = f'''
SAME {stamp} Riyadh root01a16039 ACTIVE. Nativequality WHOLE run0001 RED at
64699/source971/SAME2/972: EACH24241PASS/9FAIL/3collect/115skip,0deselect;
4NEW failures=reverse admin imports publisher/risk (4broken contracts)+11docs.
Root5d0a3c29+peer5b71be37 CLOSED exactfreeze, rawhostd19bdee5 immutable.
Originalledger/mypy6/baseline unchanged. Focus77/source reviews missedarchitecture;
component NOTaccepted. NEXT cache downward-heldL0 repair design, exactpublished
claim then focusednative+architecture and freshwhole, no waiver/dynamicimports.
Canonical33 CACHEroot26414bc7/peer01abc8ea closed; actualNEW5 cache31/base26
packetceb56b9d/statics3/freshprod0tests ready, peerpending; no actual/full138.
UTCcountermodel rootb224/peerae18 rejects general T+-uafter as UTC(M1) enclosure;
UTCdependentrefusal retained/no newclockauthority. Fundinghistory CMdraft9
556087fd read-only/publicfetch/originalweight1+cap, no fakehash/asof/prediction.
Publication3feacbcd124/124selected at64699, newRED evidence pendingnormalsync.
Guardwhole0002 historicalaccepted; reader70/cohort74/precall63 CACHEonly.
FullR11/69/18P/ENTRY/economics INCOMPLETE; v6FAILED/causeUNKNOWN,SSHreturned,
no newdeploy/retry/account/model/mail/paid/reset. SAME project/main/memory.

'''.encode()
new = old[:end] + short + old[end:]
assert topic.read_bytes() == old and new[:end] == old[:end]
topic.write_bytes(new)
changes[str(topic)] = {'before': sha(old), 'after': sha(new), 'raw_frontmatter_exact': True}
assert all(sha((root / name).read_bytes()) == digest for name, digest in pins.items() if name != 'docs/HANDOFF.md')
out = here / 'whole-red-checkpoint.json'
assert not out.exists()
out.write_text(json.dumps({'status': 'RED_PRESERVED_AFTER_BOTH_AUDITS', 'reviews': reviews, 'changed': changes,
    'other970_actual_bytes_unchanged': True, 'user_decision_file_unchanged': True,
    'next': 'Commit existingHF, ordinarysync; cache repair design then exact published actual scope.'}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'receipt': str(out), 'sha256': sha(out.read_bytes()), 'changed': list(changes)}))
