from pathlib import Path
import ast,hashlib,json
root=Path('C:/Users/NSDAA/CRYPTO')
base=root/'.cache/p4-impl/R11/resume-20261019'
here=base/'native-guard-policy-binding-v1'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
plan=base/'native-quality-prerequisite-scope-worker-01a16039-v1.json'
assert sha(plan)=='34d3988eecb9f8f0aa85eee69dde9615de5fdea6eb169f6aa148119667d18462'
freeze_path=here/'whole-before-01a16039.json'
assert sha(freeze_path)=='dcd5cdd634bab806f55234b897441a01c94212f370bacc6fe3e8cd14e56650fd'
freeze=json.loads(freeze_path.read_text())
requests={
 'src/trader/risk/market_source.py':['_OwnedMarket','OwnedMarketController._close','OwnedMarketController._publish'],
 'src/trader_domain/market_source.py':['_ProducerInvocation','_SourceOperations._begin','_SourceOperations._current','_SourceOperations._complete','_SourceOperations._abort','_SourceOperations._end'],
 'src/trader/marketdata/state.py':['_QualityPassWriter.publish','MarketStateStore._begin_quality_pass'],
 'src/trader/admin/ctl/market_source.py':['_NativeQualityPass.publish','BinanceMarketSource._source_begin','BinanceMarketSource._source_abort','BinanceMarketSource._quality_updates','BinanceMarketSource._source_complete'],
 'src/trader/marketdata/publisher.py':['VerdictPublisher.reset','VerdictPublisher.forget','VerdictPublisher.run_pass','ResumeTracker.update'],
 'src/trader_domain/market_quality.py':['_Track','VerdictHysteresis.apply'],
 'src/trader/risk/memory_store.py':['_Root'],
}
anchors=[];pins={}
for logical,wanted in requests.items():
 path=root/logical
 assert sha(path)==freeze['pins'][logical]
 pins[logical]=sha(path)
 tree=ast.parse(path.read_text(encoding='utf-8-sig'))
 mapping={}
 for node in tree.body:
  if isinstance(node,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
   mapping[node.name]=node
   if isinstance(node,ast.ClassDef):
    for item in node.body:
     if isinstance(item,(ast.FunctionDef,ast.AsyncFunctionDef)):
      mapping[node.name+'.'+item.name]=item
 for name in wanted:
  node=mapping[name]
  anchors.append({'path':logical,'name':name,'line':node.lineno,'end_line':node.end_lineno,'ast_sha256':hashlib.sha256(ast.dump(node,include_attributes=False).encode()).hexdigest()})
report={
 'schema':'same-r11-native-quality-native-cas-history-independent-design-challenge-v1',
 'reviewer':'/root/r11_feasibility',
 'status':'READ_ONLY_DESIGN_CHALLENGE_NO_SOURCE_CANDIDATE_OR_RUNTIME_CLAIM',
 'basis':{'worker_plan_sha256':sha(plan),'guard_whole_freeze_sha256':sha(freeze_path),'published_head':freeze['head'],'quality_source_pins_from_current_guard_epoch':pins},
 'agreed_boundary':[
  'A new private immutable native-quality child of existing _OwnedMarket can carry native historical publication and accepted native scratch history in one prebuilt _Root assignment, preserving _Root layout, _MarketRows/public frame and legacy publisher/store paths.',
  'All three current _OwnedMarket constructor sites must preserve the child on ordinary row publication and governing close unless an explicitly reviewed native history control changes its eligibility. Root/source and clock A-B-A remain changes even when leaf/value equality survives.',
  'First slice is explicit original fixed-bridge producer API only; original session routing, full policy compiler/current temporal/ENTRY remain pending. No legacy ASSOCIATED or public graph equality certifies a native winner.'
 ],
 'design_obligations':[
  {'id':'CAS01','fact':'OwnedMarketController._publish checks full repository._root is expected_root and operations._valid inside publication lock. Clock/financial changes can preserve market child identity while replacing the complete root.', 'required':'Preserve full-root CAS and original invocation/control/predecessor checks. A same native-quality leaf/history identity alone is insufficient; do not rebase or refresh against a newer root.', 'control':'During frozen evaluation/copy, publish original clock-only or financial-only sibling without changing Store._quality.control; native attempt must be STALE and leave current winner/history exact.'},
  {'id':'CAS02','fact':'_publish assigns repository._root before off-lock operations._discard. _SourceOperations._complete then updates slot.closed; writer outer cleanup may also run/raise or close a new descendant.', 'required':'Accepted native history must already be inside the same winning root, never installed after return PUBLISHED. A later cleanup error cannot retrospectively mark the root unpublished or roll history back. State an honest post-publication error boundary rather than promising arbitrary Python cleanup cannot fail.', 'control':'Deterministic post-CAS cleanup failure/reentrant close preserves the actual published native leaf and history in the latest descendant; no second native pass/retry/default reseed. Raw result must distinguish failure after publication.'},
  {'id':'CAS03','fact':'_QualityPassWriter.publish stages Store._quality_candidate and returns ASSOCIATED by legacy control; it ignores native publication status and swaps a separate Store shell after native CAS.', 'required':'Do not use legacy writer.publish as the acceptance/atomic dual-store bridge. First native producer API should leave legacy output/event counters/hysteresis untouched, or explicitly redesign readers/linearization before claiming paired legacy/native state.', 'control':'Legacy complete ASSOCIATED with native root STALE must not install native scratch. Reentrant later legacy publication remains latest according to its preserved legacy contract, without copying old native or old shell over it.'},
  {'id':'CAS04','fact':'VerdictPublisher.reset, forget and MarketStateStore._begin_quality_pass all close QUALITY/PASS with QUALITY_CLOSED. _source_begin sees callsite/owner but forget symbols are not in invocation.key or arguments.', 'required':'Define native reset/forget lineage explicitly. Generic QUALITY_CLOSED cannot mean clear history because every ordinary pass closes too; silently preserving native history after legacy reset/forget also violates those operations. Either narrowly wire original typed controls/actual gone set or make native follow-up unavailable after those controls until an original explicit native control repairs its own history.', 'control':'Real reset and selective forget between capture/evaluation/CAS, including equal-value rows and nested pass, must reject/discard old scratch. A next allowed native pass must derive from the explicitly controlled native predecessor rather than current mutable legacy history.'},
  {'id':'CAS05','fact':'VerdictHysteresis and _Track, publisher._seen and ResumeTracker mutate in place. Old failed legacy passes intentionally have no rollback guarantee.', 'required':'Store immutable detached accepted-native history in the native root leaf and evaluate only detached scratch. Do not alias _Track, dict/set, ResumeTracker or legacy hyst state into accepted history. Declare initial native history versus invalidated/closed history; None cannot silently mean both permission to initialize and permission to reseed after a failure.', 'control':'Abort after enter/clear/resume progression, then genuine next pass; only last actual native accepted history is used, with identical prior leaf untouched. If counters such as backward_steps are excluded from first API, state that boundary rather than silently claiming full legacy history equivalence.'},
  {'id':'CAS06','fact':'_SourceOperations is per owner/family/key bookkeeping, explicitly not thread synchronization. Nested same-key invocation increments revision and invalidates currentness; native _publish consumes the attempt once.', 'required':'History capture and final publication must bind actual same-original invocation/control and retained history predecessor. Do not add callback execution under publication lock, skip ordinary native invocation closure, or use a business generation token/default flag as replacement source authority.', 'control':'Nested genuine native/legacy begin, reset, forget and governing source close during all off-lock phases retain the later actual root; final CAS rejects before foreign getter/descriptor/callback and never retries.'}
 ],
 'nonduplicated_scope':'This review challenges winner/history mechanics only. It does not repeat worker raw inventory, arithmetic plan, source candidate, static or pytest runs.',
 'source_method_anchors':anchors,
 'tests_or_product_imports_or_live_clock_or_network_calls':False,
 'tracked_docs_memory_git_router_or_manifest_writes':False,
 'whole_gate_audit_priority':'Guard full24165 remains RUNNING; this review reads no partial gate raw and conveys no acceptance.'
}
for logical,value in pins.items():assert sha(root/logical)==value
out=base/'native-quality-native-cas-history-challenge-01a16039-v1.json'
assert not out.exists()
out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'source_pins':len(pins),'method_anchors':len(anchors),'source_writes_or_runtime':False}))
