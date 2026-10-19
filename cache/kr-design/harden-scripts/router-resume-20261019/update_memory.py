"""Update the SAME existing shared Claude memory in place, with reread conflict protection."""
from __future__ import annotations
from pathlib import Path
import os

MEMORY = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory")
NOTE = """LATEST 2026-10-19 ROUTER-FIRST RESUME, Codex win-naji/main successor session
01a15413-2b0a-7552-9ff4-1858db01f3cc, SAME claim/shared files. User is HOME/CONNECTED
and says start with router; old pause superseded. R8/R9 accepted receipts reused.
Router four original recorder files deployed12:25UTC only through sync deploy; Linux
153venues+199recorder behavior PASS, router selftests22/14/14/14PASS. All4venues13names
produce nonzero tops; first10min traffic verified60200/39826/38300/22661rows. Healthy
RC-KR2 archive unchanged/running, bulk incomplete. Public data, private NOT_CONNECTED.
Replay tool+plain11.7MB actual13symbol capture deployed; exact source/blob/oldmemory
proved in GitHub sync-state39eee73e. Gzip excluded by existing suffix rule, so plain
JSON used without changing filters. First frame-check schema1 mistake refused/rolled
back safely, corrected to real schema2, deployment PASS; source4 unaffected.
Original actual arm64 run-0001 complete, retained exit1/RED: Binance360k/Bybit360k/
Kraken720k scoped PASS; OKX3094 real subscribe ACKs falsely counted as data. Precise
harness audit fix ee83c797 deployed after focused controls; only OKX run-0002 rerun:
360k/120.000298s,0.242749core,p991.439135ms PASS. Original RED never relabelled.
LIVE unflagged Binance43.499ms/Kraken20.541ms fail20ms rule. PLAN REQUIRES Kraken
BTC+ETH/other11 split before60day clock; scoped PASS does not cancel live failure.
Split source3files reviewed CLOSED, frozen99d986e0/10c11650/22ac2325, DEPLOYED13:31UTC,
six processes recording; oldbytes preserved in router-resume/pre-split.
Shared legacygate/ownlocks, distinct files/summaries, oneFXowner, scopedgaps, maxtail
continuity, majorslegacymaintenance and shutdownexecutorjoin verified. ActualLinux
starter9/restart11/migration4 PASS;89XV+12functional+8fairness controls PASS.
Finalcanonical mandatory216run=196PASS/20behaviorskips; baselinepin819951b2 wrapper10PASS;
Native.12ssplitselftestdd7 FAILED p9958/73,CPU.667/.917;rolledbacktoolonly,REDkept.
Reviewed10s60000-frame selftest9bce6643 deployed PASS13focused+actualnative10s,
allcoldcost/max/samples+same20ms/.7/deadlinesretained;>=1actualprodlagrowadded.
Nativefirststrptime39ms vswarm.059ms substantiatescoldcost, executor5.7msnotsolecause.
NO prewarming. NativeKR120PASS720k=375069+344931,CPUs.25025/.24725,p991.771/1.79688;
independentoriginalindexhashreviewPASS. NativeBN/BY/OK360keach120sPASS,p99~1.4ms.
All12actualhashmatch+dryrunempty, all5XVnonzero600straffic. FullnewPIDlagledger13:44:
all13x4+singleFX,same5PIDs,complete208MBread;10BNunflagged21.5–26.7msfailures,
allothers0. Notjuststartup; NO24h/RCacceptance/60dayclock. Boundedbookcoverageonly,
everylag/indexretained,notalllaterbookJSONvalidation. Source87ed BinanceONLYyield16
candidate remainsSHADOWdiagnostics/binance-yield-work, controls/reviewpending.
NEXT finishBN16controls/review, pin-onlyharnessupdates, syncdeployonlyreviewedfiles,
nativeBN/live10min/fullledger; restore normalmetadata/auto-deployafterreviewedstaging.
WindowsProactorsocketpairhang retainedINFRA. Tapeunchanged;genericrollbackretained.
auto_deploy=false whileunfinished;source-first/harness-pin dependency remains.
R10 fixture-only checkpoint ed4a33f8 pushed:3testfiles repaired,42+45 focused PASS
(separate retained receipts), Ruff/format/mypy PASS; prod unchanged, R10 NOT accepted.
Useragain2026-10-19"كمل كل شي":continueSAMEfullprojectafterrouter, nogatewaiver.
Remaining R10: helperinspectsindependent global withdrawal/continuous TradFi horizon, retimed fixture
and replay/determinism/contracts/mutations/fullDocker. Reuse R8/R9; no new checkout/lane.
EVIDENCE .cache/kr-design/harden-scripts/router-resume-20261019/, R10/resume-20261019/
and docs/HANDOFF.md. /data ext4 NVMe755GB available; tune2fs absent/reserved count
unverified, statvfs excludes50.03GB. Same existing memory/sync-state mapping only.

"""

def update(path: Path, marker: str) -> None:
    original = path.read_bytes()
    text=original.decode("utf-8")
    assert marker in text
    header=NOTE.splitlines()[0]
    if header in text:
        start=text.index(header)
        end=text.index(marker,start)
        text=text[:start]+NOTE+text[end:]
    else:
        text=text.replace(marker,NOTE+marker,1)
    tmp=path.with_name(path.name+".router-update.tmp")
    tmp.write_text(text,encoding="utf-8")
    if path.read_bytes()!=original:
        tmp.unlink()
        raise RuntimeError(f"concurrent memory edit: {path.name}")
    os.replace(tmp,path)
    print(f"updated existing {path.name}")

def main() -> None:
    update(MEMORY/"MEMORY.md","LATEST 2026-10-19 (USER-REQUESTED PAUSE during R10):")
    update(MEMORY/"project_ai-trader-desktop.md","## Current R10 paused checkpoint")
if __name__=="__main__": main()
