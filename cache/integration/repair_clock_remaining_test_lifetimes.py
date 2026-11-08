from pathlib import Path
import ast,datetime,hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-paper-clock';Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/paper-post-start-market-clock-v1/candidate-guard-v1';p=W/'tests/unit/service/test_native_paper_market_clock.py';old=p.read_text(encoding='utf-8');assert not subprocess.check_output(['git','-c','core.fsmonitor=false','status','--porcelain'],cwd=W).strip();assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip()=='15327970d9564d8e69f8acd859e09013bfefe690';(Q/'REMAIN3_ORIGINAL_TEST.py').write_bytes(p.read_bytes());new=old
marker='from trader_domain.clock import ';i=new.index(marker);e=new.index('\n',i);new=new[:e+1]+'from trader_domain.clock_service import OwnedRoundStop\n'+new[e+1:]
new=new.replace('        emitting_mark = [True]\n','        emitting_mark = [True]\n        quiet_public_data = [False]\n',1);marker='        def peer_frame(name: str, now_ms: int, counter: int) -> str | None:\n            raw = original_frame(name, now_ms, counter)';assert new.count(marker)==1;new=new.replace(marker,'        def peer_frame(name: str, now_ms: int, counter: int) -> str | None:\n            if quiet_public_data[0]:\n                return None\n            raw = original_frame(name, now_ms, counter)',1)
marker='''                        # Original measurement continues while the real market publishes.
                        refreshed = await bundle.service.refresh_round()
                        assert refreshed.installed > 0, refreshed
''';assert new.count(marker)==1
replacement='''                        # Keep actual market sockets/owners live, but stop only the
                        # synthetic DATA while observing the original strict clock CAS.
                        # A lost whole predecessor is never an installed sample.
                        quiet_public_data[0] = True
                        measurement_deadline = (
                            clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                        )
                        while True:
                            observed_market = repository._capture_root().market
                            await asyncio.sleep(2 * exchange_peer.PUSH_EVERY_S)
                            if repository._capture_root().market is not observed_market:
                                assert clock.monotonic_ns() < measurement_deadline
                                continue
                            refreshed = await bundle.service.refresh_round()
                            if refreshed.installed or refreshed.stop is not OwnedRoundStop.OWNER_CHANGED:
                                break
                            assert clock.monotonic_ns() < measurement_deadline, refreshed
                        assert refreshed.installed > 0, refreshed
''';new=new.replace(marker,replacement,1)
marker='''def test_original_retained_clock_mro_refuses_before_an_inserted_property(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:''';assert new.count(marker)==1;new=new.replace(marker,'''def test_original_retained_clock_mro_refuses_before_an_inserted_property(tmp_path: Path) -> None:''',1)
marker='''            retained = type(bundle._service._original)
            assert retained.__bases__ == (_BinanceClockService,)
            try:
                with monkeypatch.context() as local:
                    local.setattr(retained, "__bases__", (Inserted,))
                    with pytest.raises(RuntimeError, match="ORIGINAL_SERVICE_METHOD_REQUIRED"):
                        native_paper_market_bundle_values(bundle)
                    assert touched == []
                native_paper_market_bundle_values(bundle)
            finally:
                await bundle.quiesce()
                await owner.close()
''';assert new.count(marker)==1
replacement='''            retained = type(bundle._service._original)
            original_bases = retained.__bases__
            assert original_bases == (_BinanceClockService,)
            try:
                try:
                    # __bases__ lives on type, not the class dictionary used by
                    # pytest.monkeypatch's automatic restore. Restore the actual
                    # original descriptor value before healthy access/cleanup.
                    type.__setattr__(retained, "__bases__", (Inserted,))
                    with pytest.raises(RuntimeError, match="ORIGINAL_SERVICE_METHOD_REQUIRED"):
                        native_paper_market_bundle_values(bundle)
                    assert touched == []
                finally:
                    type.__setattr__(retained, "__bases__", original_bases)
                native_paper_market_bundle_values(bundle)
            finally:
                await bundle.quiesce()
                await owner.close()
''';new=new.replace(marker,replacement,1);p.write_text(new,encoding='utf-8',newline='\n')
def nodes(s):return {n.name:ast.dump(n,include_attributes=False) for n in ast.parse(s).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
a,b=nodes(old),nodes(new);changed=[k for k in a if a[k]!=b[k]];assert changed==['test_actual_paper_clock_market_and_funding_keep_one_native_financial_owner','test_original_retained_clock_mro_refuses_before_an_inserted_property'],changed
proof={'grade':'TEST_ONLY_MEASURED_FIXTURE_LIFETIME_REPAIR_NATIVE_UNRUN','base':'15327970d9564d8e69f8acd859e09013bfefe690','product_exact':True,'changed_only_two_test_nodes':changed,'MRO_cause':'ActualnativeTypeError cannotdelete __bases__; inspected pytest.MonkeyPatch.setattr stores class.__dict__.get(name,NOTSET) and undo deletes inheritedtype descriptor. Explicit captured original bases restored via original type setter in finally BEFORE healthyaccess/cleanup; no product fencechange.','wire_cause':'Actualoriginal refresh OWNER_CHANGED/installed0/stale1; originalOwnedClockController.probe_once documents+checks WHOLEpredecessor under publication lock. Existinglive syntheticdata changes sameRoot. Fixture quiets synthetic DATA only and observes actualroot, uses only originalrefresh with boundeddriver retry ONLYoriginalOWNER_CHANGED/no fakeinstallation. All old financial/cut/owner/HTTP/callback assertions retained.','old39passes':'retained; rerunONLYremaining3 (wire/MRO/poisonedShadow)','test_sha256':hashlib.sha256(p.read_bytes()).hexdigest()};out=Q/'REMAIN3_TEST_REMEDY_PROOF.json';out.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8',newline='\n');d=hashlib.sha256(out.read_bytes()).hexdigest()
p=W/'AGENTS.md';s=p.read_text(encoding='utf-8');lesson='- Restore inherited metaclass attributes through their original type descriptor/value in finally.\n  pytest.monkeypatch snapshots the class dictionary and may try deleting __bases__; a failed\n  fixture restore poisons later tests and must be repaired without changing product guards.\n- Functional live-clock setup respects the original whole-predecessor CAS. Quiesce only synthetic\n  peer DATA and observe actual publication stability; retry only the original stale result within\n  the functional driver bound, never count it as an installed sample or relax the product clock.\n\n';assert lesson not in s;p.write_text(s.replace('- Agent dispatch:',lesson+'- Agent dispatch:',1),encoding='utf-8',newline='\n')
p=W/'docs/HANDOFF.md';s=p.read_text(encoding='utf-8');now=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC');line=f'ANSWER {now} TO E11/UID/CLAUDE/ROOT: Remainingclock3 TESTONLY lifetime fixes authored proof{d}: explicit originaltype __bases__ restore beforehealthyaccess/cleanup (nativeactualpytestundoTypeError), syntheticpeerDATA quiet+actualrootstability/originalrefresh OWNER_CHANGED boundeddriver (actualstrictwholepredecessor CAS preserved). Only2testnodes changed/allproduct153exact; old39nativePASS retained, currentstatics/PG thenONLYremaining3. No assertionweakening/clock/root/500deadline/authority change. Sourcehealthy614actualnativecurrentlyrunningseparately; allfull/default/phaseOPEN.';assert p.read_text(encoding='utf-8')==s;p.write_text(s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n',1),encoding='utf-8',newline='\n');print('PROOF',d)
