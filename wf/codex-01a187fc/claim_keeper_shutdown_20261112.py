"""Claim Root-released bounded CandleKeeper repair on the existing author branch."""
from datetime import datetime, UTC
from pathlib import Path
import subprocess

R=Path("C:/Users/NSDAA/CRYPTO");W=R/".claude/worktrees/p5-quality-copy-baseline"
def git(*args):return subprocess.check_output(["git","-c","core.fsmonitor=false",*args],cwd=W)
assert git("rev-parse","HEAD").decode().strip()=="eae54604ba0a76d98cd2897780d19307d8a01311"
assert git("branch","--show-current").decode().strip()=="codex/p5-quality-copy-baseline"
assert not git("status","--porcelain","--untracked-files=no","--",".",":(exclude)deploy/router/bootstrap.toml")
path=W/"docs/HANDOFF.md";text=path.read_text(encoding="utf-8")
stamp=datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
entry=f"ANSWER {stamp} TO ROOT: Codex /root/anyio_maintenance / win-naji CLAIMS ROOT-RELEASED CANDLEKEEPER SHUTDOWN OUTCOME RETIREMENT from exact eae54604 on SAME codex/p5-quality-copy-baseline. ONLY src/trader/marketdata/candle_keeper.py + existing tests/unit/marketdata/test_candle_keeper.py and this claim/rule/ledger. Frozen EAE run trees and all quality/PAPER/Clock/transport/dependencies remain held. Actual 1cd diagnostic35c18c1c failed before P4/S9; readonly report dd142320/observed4fad17e0 confirms done bootstrap outcome can be dropped and asyncio.wait does not retrieve exceptions. Need all original owned outcomes (done and pending), cancellation-safe physical join, existing crash/read/store-abandon contract, genuine async controls. No readiness/p99 causality claim. Source/static/freeze only; Root owns review/current PG and every runtime/gate/native dispatch. No open PR/current public tracked changes before claim; NEXT implement narrow outcome ownership and controls after claim sync.\n\n"
mark="## Now (current entries only)\n\n";assert mark in text;text=text.replace(mark,mark+entry,1)
summary="- حُجز إصلاح محدد لتنظيف مهام الشموع: حفظ نتيجة المهمة المكتملة وانتظار المهام الملغاة فعليًا قبل تحريرها. التنفيذ والفحص التشغيلي لم يبدآ؛ سبب تأخر جاهزية السوق ما زال عند Root.\n\n"
mark="## ملخص للمستخدم (Arabic summary for the user)\n\n";assert mark in text;text=text.replace(mark,mark+summary,1)
row="| P5 CandleKeeper shutdown outcome retirement | Codex /root/anyio_maintenance / win-naji; same codex/p5-quality-copy-baseline | CLAIMED from eae54604 under Root release. Own keeper + existing focused tests + rule/ledger/HANDOFF only. Actual 1cd failure35c18c1c and reportdd142320 retained. Source implementation then statics/new-selector freeze; Root review/PG/runtime. No readiness cure or full-phase acceptance. |\n"
anchor=next(line for line in text.splitlines(keepends=True) if line.startswith("| P5 quality copy source successor |"))
text=text.replace(anchor,row+anchor,1)
path.write_text(text,encoding="utf-8",newline="\n")
subprocess.run(["git","-c","core.fsmonitor=false","add","docs/HANDOFF.md"],cwd=W,check=True)
subprocess.run(["git","-c","core.fsmonitor=false","commit","-m","docs: claim owned candle shutdown outcome repair"],cwd=W,check=True)
print(git("rev-parse","HEAD").decode().strip())
