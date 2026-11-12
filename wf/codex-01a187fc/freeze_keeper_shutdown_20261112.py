"""Source-only inverse/selector proof and commit; runtime qualification belongs to Root."""
import ast
from datetime import datetime, UTC
import hashlib
import json
from pathlib import Path
import subprocess

R=Path("C:/Users/NSDAA/CRYPTO");W=R/".claude/worktrees/p5-quality-copy-baseline"
E=R/".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/initial-s9-source-v1/nonempty-recovery-v1/readiness-frontier-1cd-20261112"
B=Path("\\\\?\\"+str(E/"candle-keeper-retirement-v1"))
sha=lambda raw:hashlib.sha256(raw).hexdigest()
def git(*args):return subprocess.check_output(["git","-c","core.fsmonitor=false",*args],cwd=W)
assert git("rev-parse","HEAD").decode().strip()=="a70a7bf1379cd818a13ffd09219a621e4994ba9a"
baseline="eae54604ba0a76d98cd2897780d19307d8a01311"
product="src/trader/marketdata/candle_keeper.py";tests="tests/unit/marketdata/test_candle_keeper.py"
oldp=ast.parse((B/"baseline-eae"/product).read_bytes());newp=ast.parse((W/product).read_bytes())
oldclass=next(n for n in oldp.body if isinstance(n,ast.ClassDef) and n.name=="CandleKeeper")
newclass=next(n for n in newp.body if isinstance(n,ast.ClassDef) and n.name=="CandleKeeper")
oldmethods={n.name:n for n in oldclass.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
newmethods={n.name:n for n in newclass.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
assert set(newmethods)-set(oldmethods)=={"_reap_read"} and set(oldmethods)<=set(newmethods)
changed=[n for n in oldmethods if ast.dump(oldmethods[n],include_attributes=False)!=ast.dump(newmethods[n],include_attributes=False)]
assert changed==["_end_tasks","_start_reads"]
newclass.body=[oldmethods[n.name] if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in changed else n for n in newclass.body if not isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) or n.name!="_reap_read"]
assert ast.dump(newp,include_attributes=False)==ast.dump(oldp,include_attributes=False)
oldt=ast.parse((B/"baseline-eae"/tests).read_bytes());newt=ast.parse((W/tests).read_bytes())
oldnames={n.name for n in oldt.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
added=[n for n in newt.body if isinstance(n,ast.FunctionDef) and n.name not in oldnames]
assert len(added)==4 and all(n.name.startswith("test_") for n in added)
rows=[]
for node in added:
    count=1
    for decorator in node.decorator_list:
        if isinstance(decorator,ast.Call) and isinstance(decorator.func,ast.Attribute) and decorator.func.attr=="parametrize":
            params=ast.literal_eval(decorator.args[0]);params=params.split(",") if isinstance(params,str) else params
            assert "request" not in [name.strip() for name in params]
            assert isinstance(decorator.args[1],(ast.List,ast.Tuple));count*=len(decorator.args[1].elts)
    rows.append({"selector":tests+"::"+node.name,"cases":count})
assert sum(r["cases"] for r in rows)==5
newt.body=[n for n in newt.body if n not in added and not (isinstance(n,ast.ImportFrom) and n.module in {"tests.support.journal_wait","trader.marketdata.history"})]
assert ast.dump(newt,include_attributes=False)==ast.dump(oldt,include_attributes=False)
for name in [product,tests]:compile((W/name).read_bytes(),name,"exec")
logs={n:sha((B/n).read_bytes()) for n in ["RUFF1.log","FORMAT.log","RUFF2.log","FORMAT_CHECK2.log","MYPY1.log","MYPY2.log","MYPY3_FINAL2.log"]}
assert (B/"RUFF1.log").read_bytes().strip()==b"All checks passed!"
assert (B/"RUFF2.log").read_bytes().strip()==b"All checks passed!"
assert b"1 file already formatted" in (B/"FORMAT_CHECK2.log").read_bytes()
assert b"Success: no issues found in 2 source files" in (B/"MYPY3_FINAL2.log").read_bytes()
proof={"format":"candle-keeper.shutdown-source-proof.v1","status":"SOURCE_STATIC_ONLY_RUNTIME5_UNRUN",
       "baseline":baseline,"claim":"a70a7bf1379cd818a13ffd09219a621e4994ba9a",
       "product_changes":changed,"product_addition":"_reap_read","whole_product_inverse_exact":True,
       "whole_original_test_module_inverse_exact":True,"old_test_functions":sum(isinstance(n,ast.FunctionDef) and n.name.startswith("test_") for n in oldt.body),
       "selectors":rows,"new_literal_cases":5,"reserved_request_absent":True,"compile_only":2,
       "raw_sha256":{name:sha((W/name).read_bytes()) for name in [product,tests]},"static_logs":logs,
       "read_only_causal_report":"dd14232072b7eee5a50d1c10a0b54263bc7646682cd1f4aac5ef20c8fd450849",
       "effective_scope":"Root-released maintenance of original Phase3 T14 keeper used by current P5/S9; original read-only store/Clock/quality/budget contracts held. No phase scope expansion or readiness cure claim.",
       "failure_preservation":"Mypy1 stopped on three test-only flow findings; exact source/log retained. Explicit coroutine fallthrough and fresh public state reads corrected them, assertions retained. Current final2 Mypy/Ruff/format pass; no runtime.",
       "sync":"Claim sync35662 terminal1 LOCK_HELD; claim pushed normally and acknowledged by origin. No mutex override.",
       "runtime_runs":[]}
with (B/"SOURCE_PROOF_PRECOMMIT.json").open("x",encoding="utf-8") as stream:json.dump(proof,stream,indent=2)
with (B/"new_selectors.json").open("x",encoding="utf-8") as stream:json.dump([r["selector"] for r in rows],stream,indent=2)
proofsha=sha((B/"SOURCE_PROOF_PRECOMMIT.json").read_bytes())
stamp=datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
p=W/"docs/HANDOFF.md";text=p.read_text(encoding="utf-8")
line=next(line for line in text.splitlines() if "CLAIMS ROOT-RELEASED CANDLEKEEPER SHUTDOWN OUTCOME RETIREMENT" in line)
replacement=f"ANSWER {stamp} TO ROOT: Codex /root/anyio_maintenance / win-naji CANDLEKEEPER SOURCE_STATIC_COMPLETE_RUNTIME5_UNRUN from claim a70a7bf13 on SAME codex/p5-quality-copy-baseline. ONLY keeper _end_tasks/_start_reads plus new _reap_read; all other product ASTs and full old test module inverse held. Captures all original tasks, joins through repeated owner cancellation without cancelling the join, uses existing bootstrap report/error/retry handling, observes escaped read faults before discard. Existing _read/store fail-abandon path held. Four new actual-async test functions/FIVE literal cases UNRUN cover done/during-cancel boot error, retained read/store abandonment under repeated cancellation, escaped read error, and completed original history report. Configured Ruff2/format2/final Mypy2files + compile2 PASS; initial Mypy3 test-flow findings/source preserved and corrected, same-fix rule/ledger. Proof{proofsha}; evidence readiness-frontier-1cd-20261112/candle-keeper-retirement-v1. Actual1cd diagnostic35c18c1c/read-only reportdd142320 retained; NO readiness/p99 cure claim. Claim sync35662 LOCK_HELD, normal source push pending final commit. NEXT Root integrated source review/current PG then actual affected controls/gates; no author runtime/native/SSH. Canonical HANDOFF Root only; all EAE run trees, AnyIO/source/helpers/locks and other files held."
text=text.replace(line,replacement,1)
line=next(line for line in text.splitlines() if line.startswith("| P5 CandleKeeper shutdown outcome retirement |"))
text=text.replace(line,"| P5 CandleKeeper shutdown outcome retirement | Codex /root/anyio_maintenance / win-naji; same codex/p5-quality-copy-baseline | SOURCE_STATIC_COMPLETE_RUNTIME5_UNRUN this commit; original eae source/old tests inverse held except keeper2+new callback; configured statics2 and compile2 PASS. Five actual-async new cases not run. Proof "+proofsha[:12]+"; actual1cd failure/readiness cause remains. Root review/current PG/affected runtime next; no readiness or phase acceptance. |",1)
old="- حُجز إصلاح محدد لتنظيف مهام الشموع: حفظ نتيجة المهمة المكتملة وانتظار المهام الملغاة فعليًا قبل تحريرها. التنفيذ والفحص التشغيلي لم يبدآ؛ سبب تأخر جاهزية السوق ما زال عند Root."
new="- اكتمل كود إصلاح تنظيف مهام الشموع وفحصه الساكن: تُقرأ النتائج المكتملة، وتبقى المهام الملغاة محفوظة حتى تنتهي فعليًا. خمس حالات جديدة جاهزة ولم تُشغّل بعد؛ Root يراجع ويؤهل التشغيل. لم نعتبره علاجًا مثبتًا لتأخر جاهزية السوق."
assert old in text;text=text.replace(old,new,1);p.write_text(text,encoding="utf-8",newline="\n")
p=W/"docs/spec/mistakes-ledger.md";text=p.read_text(encoding="utf-8")
anchor="| 2026-11-12 | Codex/Root + anyio_maintenance helper |"
line=next(line for line in text.splitlines() if line.startswith(anchor))
text=text.replace(line,line+"\n| 2026-11-12 | Codex anyio_maintenance helper | New shutdown controls left a coroutine fallthrough and relied on mutable attribute narrowing across await | Mypy1 three source-only findings, no tests run; original source/log retained | Static control flow does not infer asynchronous mutation of an owner attribute | Explicit impossible fallthrough and recapture fresh public task/report state after await; original assertions and product source held | candle-keeper-retirement-v1/MYPY1.log and source-mypy1; current MYPY3_FINAL2.log PASS |",1)
p.write_text(text,encoding="utf-8",newline="\n")
allowed={product,tests,"AGENTS.md","docs/spec/mistakes-ledger.md","docs/HANDOFF.md"}
assert set(git("diff","--name-only").decode().splitlines())==allowed
subprocess.run(["git","-c","core.fsmonitor=false","add",*sorted(allowed)],cwd=W,check=True)
subprocess.run(["git","-c","core.fsmonitor=false","commit","-m","fix: retain and observe owned candle shutdown outcomes"],cwd=W,check=True)
head=git("rev-parse","HEAD").decode().strip();tree=git("rev-parse","HEAD^{tree}").decode().strip()
assert set(git("diff","--name-only",baseline,head).decode().splitlines())==allowed
assert not git("status","--porcelain","--untracked-files=no","--",".",":(exclude)deploy/router/bootstrap.toml")
protected=git("ls-tree",head,"--","deploy/router/bootstrap.toml").decode().strip()
assert protected==git("ls-tree",baseline,"--","deploy/router/bootstrap.toml").decode().strip()
frozen={"head":head,"tree":tree,"baseline":baseline,"allowed_changed_paths":sorted(allowed),"proof_sha256":proofsha,
        "selectors_sha256":sha((B/"new_selectors.json").read_bytes()),"new_cases":5,"runtime":"UNRUN",
        "protected_name_git_metadata_only":protected,"source_sha256":proof["raw_sha256"],"status":"SOURCE_STATIC_REVIEW_READY"}
with (B/"FROZEN.json").open("x",encoding="utf-8") as stream:json.dump(frozen,stream,indent=2)
print(json.dumps(frozen,indent=2))
