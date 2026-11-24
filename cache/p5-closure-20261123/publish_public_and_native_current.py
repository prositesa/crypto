"""Publish actual terminal evidence using the existing owned commit pipeline."""
import hashlib
import importlib.util
from pathlib import Path

repo = Path('C:/Users/NSDAA/CRYPTO')


def module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


guard = module('checked_git_evidence', Path(__file__).with_name('checked_git_evidence.py'))
committer = module('checked_commit', repo / '_wf/codex-01a20b61/checked_commit.py')


def git(*args: str) -> str:
    return guard.git(repo, *args)


assert git('branch', '--show-current') == 'main' and not git('status', '--porcelain')
git('fetch', 'origin', 'main')
git('merge', '--ff-only', 'origin/main')
head = git('rev-parse', 'HEAD')
path = repo / 'docs/HANDOFF.md'
before = path.read_bytes()
lines = before.decode().splitlines(keepends=True)
changes = {
    '- **Current P5 source:**': '- **Current P5 source:** Rootcarrier2b19ceca6d; Coreproductda869ba81c plus8f55fixture-only real observation before firstintake isolated/unqualified. Nativeinitial staleguard10.264s/10s (economic audit3) causally fixed by existing real producer: newaudit10 gives2.308s initial and9.837s secondguard, bothusable; no restamp/TTL/Human edit. Nextnativefirsterror SYSTEM.claim_sent retainedjobtimeout: actual freshSettingsWriter handoff=min3settings, TX1reserve happens beforedispatch; only1.2559s remains at sendcut, requestlatest_sign7.2559s andouterfunctional13.6335s remain. Constructor/timing measurementnext, no budget/cache change. Native8f55 clean/archived47e359b2/removed/frozenremoved; origin UNREACHED, no nativeorigin timingclaim. All18exit/fullgates/review/mutations/release remainOPEN.',
    '- **ROUTER-PHASE-DEDICATED-TARGETS-20261124 / USER ASSIGNMENT:**': '- **ROUTER-PHASE-DEDICATED-TARGETS-20261124 / USER ASSIGNMENT:** Phase5/Root=test3/.5, Phase6/01a20b61=test/.3, Phase7/01a20b62=test2/.4; explicitselectors/no borrowing. Current Phase5native8f55 TERMINAL, officialremoved/archive47e359b2/ownedfrozenremoved; no liveRootnative reservation now. NextRoot timingprobe claims/census beforelaunch. P6/P7 mayuse their ready own-target jobs under global2 until measured3-containerprobe; do notinfer3capacityfromallocation. Phase5Data native waits its knownreviewrepair, notqueued onanothertarget. No RouterOS act.',
    '| DATA-QUICK-SOURCE-20261124 |': '| DATA-QUICK-SOURCE-20261124 | Root Codex01a20925 | PR215 nowed3e692464 docs atopcoherente0ce. Actual e0ce fullPGGREEN/x86B1726PASS+A502PASS, cleanunchangedreceipts/archivesc27dfbda/b5f8035a, both runtreesremoved. FinalintegratedreviewOPEN1: earlyalready-detached supervisor beforefirstSCMdatagram canoutlivefixture cancellation/readerclose. Sameauthor owns boundedprivateDescendantOwner beforelaunch (realLinuxsubreaper/childcustody), no globalpytestreaper orbusinesslauncheredit. Nativee0ce notlaunched; no releaseclaim. Input2518files readbackarchivece9aa531 thenownedpinnedsource removed; originalsretained. Finalchangedsourceproof/review/gates/deploy pending. |',
    '| P5-ECONOMIC-CUT-20261124 |': '| P5-ECONOMIC-CUT-20261124 | Root Codex01a20925 / p5_waveb_core helper | da869 product +8f55initialproduction-observation fixture step isolated. Native freshguard age2.308/9.837s vsunchanged10s nowusable; normaloldstale refusal resolvedwithoutloosening. NextSYSTEMclaimsent TimeoutError has1.2559s sendcutafterTX1; actual handoffconstructor/phase timingbeingmeasured, no guessedextension. Origin remainsUNREACHEDnatively; x867repeatedjoins/deadlineRED retained. Bothnative8f55 cleanup/archive47e359b2/frozenremoved proven, test3idle untilnextclaim. Full productionfixture/retry/action/per-read adoption debt andallphaseexitsOPEN. |'
}
seen = set()
for i, line in enumerate(lines):
    for prefix, value in changes.items():
        if line.startswith(prefix):
            assert prefix not in seen
            seen.add(prefix)
            lines[i] = value + '\n'
assert seen == set(changes)
ledger = repo / 'docs/spec/mistakes-ledger.md'
old_ledger = ledger.read_bytes()
entry = ('\n\n### Checked Git failures must preserve original output (Root,2026-11-24)\n\n'
    'The public e0ce result/cleanup commit succeeded locally, but its first push returned exit1 through a capture_output/check wrapper whose uncaught CalledProcessError omitted captured stdout/stderr. The original push cause is unavailable and is not attributed to the network. A direct normal retry then pushed ed3e692464 successfully without force. Root checked_git_evidence.py now writes original stdout/stderr/exit to a unique canonical git-failures artifact before raising, and the existing P6 owned-path/fail-fast pipeline is reused with that runner. The actual read-only invalid Git command control preserved its stderr, raised, and ran no dependent mutation (e96cf52c evidence). Guard SHA256 ' +
    hashlib.sha256(Path(guard.__file__).read_bytes()).hexdigest() +
    '; workflow-only, no product import or Windows product-test credit.\n')
assert b'### Checked Git failures must preserve original output' not in old_ledger
assert path.read_bytes() == before and ledger.read_bytes() == old_ledger
assert git('rev-parse', 'HEAD') == head and not git('status', '--porcelain')
path.write_text(''.join(lines), encoding='utf-8', newline='')
ledger.write_bytes(old_ledger + entry.encode('utf-8'))
committer.pipeline(repo, 'docs: record public x86 passes and actual native settings horizon',
    ['docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'], 'HEAD:main', guard.runner)
print(git('rev-parse', 'HEAD'))
