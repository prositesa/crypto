"""Read-only source/log diagnosis. Writes only a new ignored evidence report."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess

R=Path("C:/Users/NSDAA/CRYPTO")
W=R/".claude/worktrees/run-s9-new2-1cd-x86"
E=R/".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/initial-s9-source-v1/nonempty-recovery-v1"
def io(p):return Path("\\\\?\\"+str(p))
sha=lambda raw:hashlib.sha256(raw).hexdigest()
D=E/"eae-supplier-integration-20261112/DIAG-S9-NEW2-1CD-X86-A"
actual=io(D/"ROOT_ACTUAL_RESULT.json").read_bytes()
assert sha(actual)=="35c18c1c82509f29853625bd1edb04b66d420fb60e22444418f2edd1422ef282"
log=io(D/"actual-results/pytest-A.log").read_bytes()
assert sha(log)=="7fb70491e9d770fe1170f05d43f6644e9c605d3159eba242f81f3140e4f47b8f"
lines=log.decode("utf-8").splitlines()
line=next(x for x in lines if x.startswith("E ") and "Failed: actual native history/quality unavailable" in x)
decoder=json.JSONDecoder()
quality,_=decoder.raw_decode(line.split("paired_quality=",1)[1])
trace,_=decoder.raw_decode(line.split("original_http_trace=",1)[1])
pages=ast.literal_eval(line.split("HANDLER_GENERATED=",1)[1].split("; HANDLER_GENERATED_overflow=",1)[0])
widths={"1m":60000,"3m":180000,"5m":300000,"15m":900000}
assert [p[0] for p in pages]==list(widths)
counts=[(last-first)//widths[frame]+1 for frame,first,last in pages]
assert counts==[499]*4
assert trace["cost_measurement"]=="UNMEASURED" and trace["page_observation"]["grade"]=="UNMEASURED"
assert trace["typed_copy_contributors"]["grade"]=="UNMEASURED" and trace["overflow"] is True
assert len(trace["events"])==128 and len(trace["faults"])==9
assert all(row[1:4]==["CONNECT","TIMEOUT","deadline_expired"] for row in trace["faults"])
head="1cd8ba237acdd12d6e01161c46ec956bde490765"
def git(*args):return subprocess.check_output(["git","-c","core.fsmonitor=false",*args],cwd=W)
assert git("rev-parse","HEAD").decode().strip()==head
source_files=["tests/unit/service/test_native_paper_operating_recovery.py","tests/unit/service/test_native_paper_order_records.py","tests/unit/service/test_native_paper_read_data.py","tests/unit/service/test_native_paper_initial_state.py","tests/support/journal_wait.py","src/trader_domain/quality_publication.py","src/trader/marketdata/session.py","src/trader/marketdata/history.py","src/trader/marketdata/candle_keeper.py","src/trader/sys/service/paper_clock.py","src/trader/admin/ctl/market_real_wiring.py"]
source={}
for name in source_files:
    raw=(W/name).read_bytes();assert raw==git("show",head+":"+name),name
    source[name]=sha(raw)

report={
 "format":"s9.readiness-frontier-readonly.v1",
 "status":"READ_ONLY_DIAGNOSIS_NO_REPAIR_OR_RUNTIME_ACCEPTANCE",
 "source_head":head,"source_tree":"b5d7a73529e7a246865b39898f02ba2ed89e8a9d",
 "actual_result_sha256":sha(actual),"actual_log_sha256":sha(log),"actual_run":"DIAG-S9-NEW2-1CD-X86-A",
 "scope":"Real failing NOT_SENT/reopen case at its shared P5 market-readiness precondition. No Docker/native/profiling/test rerun and no product/test/helper/lock edits.",
 "conclusion":"The current measured blocker is failure to make live market/history progress while the event loop is severely delayed and shared HTTP attempts expire. No evidence in this run attributes a measured duration to the typed quality-copy path; its one stack sample makes it a concrete measurement target, not a proved sole cause. The S9 NOT_SENT/reopen behavior was never reached. A separate child-task error-retirement defect is visible in source and consistent with the teardown warning.",
 "measured_facts":[
  {"fact":"Only the cancellation case passed. The actual NOT_SENT case failed before _complete_actual_not_sent or _actual_completed_s9; reopen after asyncio.run was never reached.","source":"test_native_paper_operating_recovery.py:310-325; pytest-A.log:387-389"},
  {"fact":"D1 coverage count0, incomplete true; required30 days. Handler generated four pages (1m/3m/5m/15m), exactly499 bars each. 15m coverage499 incomplete; 1h/4h coverage0. This is not evidence of a malformed499-vs500 page.","source":"pytest-A.log:387; test_native_paper_order_records.py:439-494"},
  {"fact":"Bootstrap started1, completed0, partial0, crashes0 at the snapshot. bootstrap_pages0 is accumulated only from a finished bootstrap report, so it cannot mean zero ingestion; the same snapshot has15m499 bars.","source":"candle_keeper.py:293-322; pytest-A.log:387"},
  {"fact":"Stored symbol and global judgments are from the same published pass. Both are UNKNOWN, with clock unusable/invalidated, resync pending, link disconnected and book buffering. The observation grade BOUNDED_SAME_PUBLISHED_PASS is a coherence grade, not a ready quality PASS.","source":"pytest-A.log:387; test_native_paper_order_records.py:1873-1968"},
  {"fact":"Same-pass loop p99=7339ms (14 samples), lag p95=10782ms (138 samples), excess7251ms; REST RTT sample289ms. HTTP trace contains nine CONNECT/TIMEOUT/deadline_expired faults from14.419s through26.890s. It records128 events and overflow=true; max concurrency4, entry inflight0, failure inflight2/holders0.","source":"pytest-A.log:387"},
  {"fact":"The scheduled10s faulthandler sample caught the event-loop thread at QualityPassPublication.__post_init__ line393 through copy_quality_pass -> MarketSource._clone -> _copy_market_value -> OwnedMarketController._publish -> source completion -> publisher.run_pass. Store-writer and retained-job thread samples were idle in executor workers.","source":"pytest-A.log:404-426,461-485; test_native_paper_order_records.py:1590,1629"},
  {"fact":"Cost, page-path and typed-copy contributor observations are explicitly UNMEASURED for this invocation: the test passes observe_cost=False and leaves observe_pages=False. Transport event ordinals identify asyncio tasks, not request URLs/endpoints; the prefix cannot map each timeout to a specific history or book request.","source":"test_native_paper_operating_recovery.py:316-318; test_native_paper_order_records.py:1483-1549; pytest-A.log:387"},
  {"fact":"A candles bootstrap task finished with an un-retrieved ExceptionGroup containing four PAPER_CLOCK_LIFETIME_CLOSED failures through fetch_klines -> exchange_now -> require_current_metadata line379. The log contains no clock-close timestamp/task ownership join establishing its order relative to hub shutdown and the readiness timeout.","source":"pytest-A.log:519-697; paper_clock.py:354-379"},
 ],
 "source_invariant_finding":{
  "owner":"Root market-data/session owner; coordinate lifetime ordering with Claude runtime/service owner",
  "finding":"CandleKeeper._end_tasks snapshots only unfinished child tasks, cancels them, awaits asyncio.wait, then clears _reads/_boot_task. asyncio.wait does not retrieve child exceptions, and already-finished children are omitted entirely. Therefore the owner can report no live tasks while still losing a finished bootstrap error. The observed un-retrieved named task is consistent with this concrete source defect; it does not establish the cause of the earlier readiness failure.",
  "source":"src/trader/marketdata/candle_keeper.py:162-165,191-202,293-304",
  "narrow_correction_proposal":"Retain the exact owned task set including already-terminal tasks; cancel only unfinished originals; join all originals and consume/record each non-cancellation failure through the existing error owner before clearing references. Preserve error identity and repeated-cancellation ownership. Do not merely suppress warnings, relax the Clock closed guard, or claim a live-task count alone proves error retirement.",
  "qualification_needed":"An owner-authored focused control for a bootstrap already failed before shutdown and one failing during cancellation; original error stays reported and no un-retrieved task remains. This child has not edited or run those controls.",
 },
 "readiness_correction_frontier":{
  "not_yet_justified":"No readiness source patch can be selected causally from this run alone. Do not increase30s wait, lower30-day coverage, skip quality copies/validation, disable freshness checks, inject prices or borrow another Clock. Do not relabel the499-bar valid first page as a parser/off-by-one defect.",
  "smallest_next_measurement_proposal":"Root may reuse the existing exact-source page and cost observation paths on this same failing entry to join actual PAGE_FETCH/HTTP/STORE/ADD/PUBLISH boundaries and identify actual copy contributor count/duration. The currently saved10s stack only identifies a path to measure. Preserve any observer overhead/overflow qualification and avoid treating inclusive prefix timings as exclusive CPU attribution. No such run was launched here.",
  "decision_rule":"If measured repeated validated graph copying dominates the real event-loop window, optimize only that measured redundant work while preserving fresh graph ownership, original row/time association and all validation. If the page frontier instead shows refusal/parser/store/producer failure, repair that actual boundary. Source inspection alone does not decide between them or quantify concurrent host scheduling effects.",
  "existing_work":"The delivered eae supplier changes already present at1cd are retained. This report requests no replay of their passed controls or another stale fix.",
 },
 "source_hashes":source,
 "remaining_unknowns":["Actual duration/contribution of the sampled copy path and other synchronous work","Exact request/page mapping beyond the128-event prefix","Clock-close versus last bootstrap-child access ordering","Whether host scheduling/load materially contributed during this particular run","Whether AnyIO4.16 fixes the separate unclosed-socket warning here; current causality remains unproven"],
 "actions_performed":{"source_edits":[],"tests":[],"runtime_probes":[],"native_or_ssh":[],"report_only":True},
 "handoff":"Root owns canonical HANDOFF. S9/recovery behavior remains UNRUN beyond readiness; source/helper/dependency packets for AnyIO remain frozen. Earlier end sync44062 ended1 LOCK_HELD; no override/retry.",
}
O=io(E/"readiness-frontier-1cd-20261112");assert not O.exists();O.mkdir()
observed={"format":"s9.readiness-observed-extract.v1","source_log_sha256":sha(log),"source_failure_line":388,"paired_quality":quality,"original_http_trace":trace,"handler_page_sizes":list(zip([p[0] for p in pages],counts,strict=True)),"scope":"Existing immutable log extraction only; no new observation"}
for name,value in [("CAUSAL_REPORT.json",report),("OBSERVED_FRONTIER.json",observed)]:
    with (O/name).open("x",encoding="utf-8") as stream:json.dump(value,stream,indent=2)
assert git("rev-parse","HEAD").decode().strip()==head
print(json.dumps({"directory":str(E/"readiness-frontier-1cd-20261112"),"report_sha256":sha((O/"CAUSAL_REPORT.json").read_bytes()),"extract_sha256":sha((O/"OBSERVED_FRONTIER.json").read_bytes()),"source_files_verified":len(source),"runtime_runs":0},indent=2))
