"""Update the existing handoff/shared memory after both completed actual audits."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import re
import subprocess
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda data: hashlib.sha256(data).hexdigest()
load = lambda p: json.loads(p.read_bytes())
reviews = {
    'actual77-root-completed-audit.json': '8353e35f822cc1671d5c6faa9f153d37958af9060958256d1914941eda0cb366',
    'actual77-independent-terminal-peer-r11-v1.json': 'b0b23fe767be9ba4b4d0baf5ef7806c0aed0ba94cfcb4264fc3753e1d3b50c35',
}
for name, digest in reviews.items():
    assert sha((here / name).read_bytes()) == digest and load(here / name)['actual77_pass']
freeze = load(here / 'actual77-before.json')
pins = freeze['actual_expected971_pins']
assert len(pins) == 971 and all(sha((root / name).read_bytes()) == digest for name, digest in pins.items())
assert all(sha(Path(name).read_bytes()) == digest for name, digest in freeze['shared_memory_pins'].items())
assert subprocess.check_output(['git', 'status', '--porcelain'], cwd=root).decode().strip() == freeze['status_porcelain']
stamp = datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=3))).strftime('%Y-%m-%d %H:%M')
hf = root / 'docs/HANDOFF.md'
old = hf.read_bytes()
marker = b'## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)'
assert old.count(marker) == 1
at = old.index(b'\n', old.index(marker)) + 1
note = f'''
- {stamp} Riyadh SAME win-naji/Codex01a16039 ACTIVE parallel continuation.
  Exact native quality actual5+2 adopted under previously published ee7a1a83 claim:
  admin/ctl/market_source.py, marketdata/publisher.py, risk/market_source.py,
  trader_domain/market_source.py, trader_domain/quality_publication.py; new
  tests/unit/ctl/test_native_quality_producer.py and marketdata/test_native_quality_inputs.py.
  Source20/test24 bundlef19ca78a, adoption63968226; original5 backups exact and
  other964 original tracked bytes unchanged. Root source8cd089b9 and peerac0e5f02
  reviewed the native producer/math/time/full-root CAS/held metadata/cleanup;
  all originalSourceOps AST and declared legacy paths preserved. Source raws,
  accepted history and operands freeze BEFORE original SystemClock M0/U/M1;
  only detached scratch computes monotonic M1 quality. Atomic owned winner+
  continuation under full-root CAS; reset/forget block continuation, retain winner.
  QUALITY NATIVE_PASS never repairs legacyPASS or wildcard closure. No legacy
  state/hysteresis writes, source dispatch under lock, new clock authority or
  fabricated UTC(M1). Real UTC-dependent candle/session consumers still refuse.
  Original matrix76 RED56+20 and repair20 RED10+10 retained. Fixture24 arms only
  after ORIGINAL controller historycopy returns, attacks once, preserves every
  old assertion plus copied==[True]/originalcopyidentity. Source5 unchanged.
  Fresh final20 PASS + disjoint old56 =76 unique CACHE cases (not a single final76
  run); root e22e8a53 + peer8fe9821c CLOSED. Four original affected modules202
  actually collected/PASS76+70+42+14, zero fail/error/skip/deselect; roota84627dc
  + peer6a81dad1 CLOSED. Original functional late-dispatch causalRED2 retained,
  identical testAST now PASS2 on fixedsource, no wrongphase10 reused.
  Actual statics7 Ruff/checkformat+strict GREEN3 dd37a458; ordinary Linux CLI
  R11-NATIVE-QUALITY-ACTUAL77/run0001 GREEN77PASS (new76+importhygiene1), no
  failures/errors/skips/deselections, Python3.14.8/imageb04f/snapshot9720skipped.
  Hostba23e5de; root8353e35f + independent b0b23fe7 CLOSED allactual971/SAME2/
  hash-only appsetting/snapshot972/head/status BEFORE this checkpoint. Guard
  component whole0002 remains accepted24169/EACH A/B with exact originaldebt.
  Native quality WHOLE gate not run/accepted yet: NEXT commit+ordinarysync,
  confirmcleanpublishedHEAD then fresh971/SAME2/972 freeze, ONE normal
  scripts/linux_gate.py gate --label R11-NATIVE-QUALITY. Forecast24245/EACH,
  not observed. Ledger0e2b8548/baseline41f3dfa9 unchanged. FullR11/69/effective18P/
  evaluate-recheck/nativeUTCconsumer/nonflat/orders/protection/economics INCOMPLETE.
  Vault authenticated reader CACHE CLOSED packet4b72cd96/rootb60ebbf4: 70/EACH
  A/Bx64+ARM, statics3, fresh12functionalmutants,299raw+8externalpins; source20
  is17parentrawexact+olderrorsprefix/3fixedIOclasses+newreader/newtest. Original
  complete bounded file authenticates once, original precedence, noentrydecrypt;
  helddirfds/nofollow/exactmodes/uid/limits/stability/singleclose/closederrors.
  Initial69+1 test-oracle RED preserved; eqFalse recordidentity replaced only by
  detachedidentity+all5fields, wholeoldtestAST retained. Private native Linux
  fixtures only; no actualSI3/importgrant/writer/durability/keyintake/serviceOPEN.
  Root auditor metadata-only name/rawfailure classification stops retained with
  corrected audit8351e96e; no source/test/runtime rerun for those audit corrections.
  Selected additive publicationd55d016f at main ee7a1a83/state2b4635b0 proved
  141/141 new selectedclosed evidence rawexact, including guardwhole2/cohort74/
  precall63; no allcache completeness claim. Active quality/reader not in that
  publication set and need later ordinarysync/selective audit.
  Cohort74/precall63/dispatch87/grounding75/rolecards/eval remain bounded CACHE;
  actualB6/B7/B8 assembly/journal/adapter absent, time/CLI calibration unqualified,
  no model-quality/economic improvement assertion. Parallel read-only proposals
  inspect nativeUTCconsumer and actualprecall integration gaps; no new grant.
  Provider v6 FAILED/installedfalse/causeUNKNOWN; SSH returned. No new deploy,
  retry/tuning/account/model/mail. Same main/project/SAME2; no new user decision
  inferred from these implementation choices, readme-answers unchanged.
'''.encode('utf-8')
new = old[:at] + note + old[at:]
lines = new.split(b'\n')
updates = {
    b'| P4 chunk B (R8-R14': b' | ACTIVE SAME R11. Quality actual7 f19ca/adoption63968226 under ee7 claim; CACHE76unique+affected202 CLOSEDroot+peer, actual77 GREEN/root8353e35f+peerb0b23fe7/statics3GREEN. Wholequality pending commit+sync/fresh971-SAME2-972; forecast24245/leg not observed. Guard component whole0002 accepted24169/leg exactdebt. FullR11/69/18P/ENTRY/economic evidence INCOMPLETE. |',
    b'| Linux SAFE BOX foundation (existing SI3/SI7)': b' | ACTIVE CACHE. Composition133/rootbbb0e939/coremail55/peer30a22db1 and authenticatedreader70x4 packet4b72cd96/rootb60ebbf4 CLOSED; statics3/fresh12functionalcontrols. Reader3delta only, no actualSI3/importgrant/writer/keyintake/mail/deploy/service acceptance. |',
}
for prefix, status in updates.items():
    matches = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(matches) == 1
    i = matches[0]
    ending = b'\r' if lines[i].endswith(b'\r') else b''
    parts = lines[i].split(b' | ')
    assert len(parts) == 3
    lines[i] = b' | '.join(parts[:2]) + status + ending
new = b'\n'.join(lines)
backup = here / 'actual77-checkpoint-preimages'
backup.mkdir(exist_ok=False)
(backup / 'HANDOFF.md').write_bytes(old)
assert hf.read_bytes() == old
hf.write_bytes(new)
changes = {'docs/HANDOFF.md': {'before': sha(old), 'after': sha(new)}}
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
index = memory / 'MEMORY.md'
old = index.read_bytes()
(backup / 'MEMORY.md').write_bytes(old)
end = old.index(b'\n')
first = old[:end]
ending = first[len(first.rstrip(b'\r')):] + b'\n'
new = b'- [AI trader desktop app](project_ai-trader-desktop.md) - SAME: quality actual7/77GREEN root+peer; whole24245 forecast pending sync/freeze; guardwhole accepted; cohort74/precall63/reader70 cache CLOSED; fullR11 incomplete; v6FAILED/causeUNKNOWN (2026-10-22)' + ending + old[end + 1:]
assert index.read_bytes() == old
index.write_bytes(new)
changes[str(index)] = {'before': sha(old), 'after': sha(new)}
topic = memory / 'project_ai-trader-desktop.md'
old = topic.read_bytes()
(backup / 'project_ai-trader-desktop.md').write_bytes(old)
front = list(re.finditer(rb'(?m)^---\r*$', old))
assert len(front) >= 2 and front[0].start() == 0
end = old.index(b'\n', front[1].end()) + 1
note = f'''\nSAME {stamp} Riyadh root01a16039 ACTIVE. Nativequality exact5+2 actualadopted\n63968226/source20-test24f19c under published ee7 claim. CACHE76unique=56old+\n20fresh afteroriginalcopy once, red76/red20 kept; root e22e/peer8fe9. Fouraffected\n202actualPASS root a846/peer6a81. Actual77 new76+importhygiene GREEN, statics3\nGREEN; root8353e35f/peerb0b23fe7 closed971/SAME2/972 before this checkpoint.\nNEXT commit+sync, cleanpublishedfreshfreeze then ONE normalwhole R11-NATIVE-QUALITY;\nforecast24245/EACH notobserved. Guardwhole0002 component accepted24169/EACH with\noriginalledgerdebt exact. FullR11/69/18P/UTCconsumer/evaluate-recheck/ENTRY/economics\nINCOMPLETE; no newclockauthority. Vaultreader70x4 packet4b72/rootb60ebbf4 CACHE\nCLOSED (17base+errorsprefix3append+2new, statics3, fresh12controls); noactualSI3/\nwriter/keyintake/OPEN/deploy. Cohort74/precall63 cacheclosed, runtimeintegration\nabsent/time+CLIunqualified. Additivepublicationd55d016f141/141selected atmain ee7/\nstate2b4635, quality/reader activeevidence notinthatset. V6FAILED/causeUNKNOWN;\nSSHreturned, no retry/tuning/install/account/model/mail/routeraction. Sameproject/\nmain/sharedmemory; no newuserdecision inferred/readme-answers unchanged.\n\n'''.encode()
new = old[:end] + note + old[end:]
assert topic.read_bytes() == old and new[:end] == old[:end]
topic.write_bytes(new)
changes[str(topic)] = {'before': sha(old), 'after': sha(new), 'raw_frontmatter_exact': True}
assert all(sha((root / name).read_bytes()) == digest for name, digest in pins.items() if name != 'docs/HANDOFF.md')
out = here / 'actual77-checkpoint.json'
assert not out.exists()
out.write_text(json.dumps({'status': 'CHECKPOINT_AFTER_BOTH_ACTUAL77_AUDITS', 'reviews': reviews, 'changed': changes,
    'other970_actual_bytes_unchanged': True, 'user_decision_file_unchanged': True,
    'next': 'Commit exact7+existingHF, ordinarysync then clean971/SAME2/972 wholefreeze. No fullR11 acceptance.'}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'receipt': str(out), 'sha256': sha(out.read_bytes()), 'changed': list(changes)}))
