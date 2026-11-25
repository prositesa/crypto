"""CACHE-only continuation of the actual B33 causal fixture repair."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT=Path(__file__).resolve().parent
BASE='c39ccbd355f1a3addbefb26d859b5259b7bc166a'
paths=['tests/unit/service/test_native_paper_contract_prices.py','tests/unit/service/test_native_paper_service.py']
changes={}

for relative in paths:
    before=subprocess.check_output(['git','show',f'{BASE}:{relative}'],cwd=ROOT)
    assert (ROOT/relative).read_bytes()==before
    text=before.decode('utf-8')
    if relative.endswith('test_native_paper_contract_prices.py'):
        marker='''                        peer.frozen_event_ms = clock.now_utc_ns() // NS_PER_MS + 60_000
'''
        prefix='''                        # The previous control intentionally aged its retained price.
                        # Wait for genuine public mark/top receipts before asking the
                        # later future-event guard to decide this separate control.
                        public_deadline = clock.monotonic_ns() + FUNCTIONAL_NS
                        while True:
                            public_snapshot = runtime.hub.view.symbol(BTC.symbol)
                            public_clock = market_reader.capture_clock()
                            public_stamps = (
                                ()
                                if public_snapshot is None
                                or public_snapshot.mark is None
                                or public_snapshot.top is None
                                else (
                                    public_snapshot.mark_received_mono_ns,
                                    public_snapshot.top_received_mono_ns,
                                )
                            )
                            if public_stamps and all(
                                stamp is not None
                                and 0 <= public_clock.monotonic_ns() - stamp <= maximum_age
                                for stamp in public_stamps
                            ):
                                break
                            assert clock.monotonic_ns() < public_deadline, (
                                "original public receipts did not recover before future control"
                            )
                            await asyncio.sleep(0.02)
'''
        assert text.count(marker)==1
        text=text.replace(marker,prefix+marker)
        old='''                        assert future.event_ms * NS_PER_MS > clock.now_utc_ns()
                        with pytest.raises(ValueError, match=r"^future native market event$"):
                            market_reader.observation(
                                prior.profile,
                                prior,
                                market_reader.capture_clock(),
                                max_age_ns=maximum_age,
                            )
'''
        new='''                        assert future.event_ms * NS_PER_MS > clock.now_utc_ns()
                        future_snapshot = runtime.hub.view.symbol(BTC.symbol)
                        assert future_snapshot is not None
                        assert future_snapshot.mark is not None
                        assert future_snapshot.top is not None
                        future_stamps = (
                            future_snapshot.mark_received_mono_ns,
                            future_snapshot.top_received_mono_ns,
                            future.received_mono_ns,
                        )
                        # Capture the owned operation point after reading the actual
                        # receipts; no Clock, receipt or freshness limit is replaced.
                        future_clock = market_reader.capture_clock()
                        assert all(
                            stamp is not None
                            and 0 <= future_clock.monotonic_ns() - stamp <= maximum_age
                            for stamp in future_stamps
                        ), "future control requires actual current native receipts"
                        assert future.event_ms * NS_PER_MS > future_clock.now_utc_ns()
                        with pytest.raises(ValueError, match=r"^future native market event$"):
                            market_reader.observation(
                                prior.profile,
                                prior,
                                future_clock,
                                max_age_ns=maximum_age,
                            )
'''
        assert text.count(old)==1
        text=text.replace(old,new)
        scopes=['test_actual_raw_price_reuses_maximum_closed_history_and_keeps_native_lineage']
    else:
        old='''            assert [name for name, _thread in retirement.rows] == [
                "quiesce_economic",
                "stop",
                "quiesce",
                "close",
            ]
'''
        new='''            # Execution-owned Tasks drain first. The second Source drain follows
            # independent preview collection retirement, before borrowed providers.
            assert [name for name, _thread in retirement.rows] == [
                "quiesce_economic",
                "quiesce_economic",
                "stop",
                "quiesce",
                "close",
            ]
'''
        assert text.count(old)==1
        text=text.replace(old,new)
        scopes=['test_genuine_fresh_core_opens_paper_once_before_loader_and_returns_original_active_graph']
    ast.parse(text,filename=relative)
    for prefix,data in (('before',before),('candidate',text.encode('utf-8'))):
        target=OUT/prefix/relative
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(data)
    changes[relative]={'before_sha256':hashlib.sha256(before).hexdigest(),'candidate_before_format_sha256':hashlib.sha256(text.encode()).hexdigest(),'scopes':scopes}
(OUT/'AUTHORING.json').write_text(json.dumps({'base':BASE,'paths':paths,'changes':changes,'scope':'CACHE_TEST_ONLY_NO_PRODUCT_RUNTIME_GATES'},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'paths':len(paths),'base':BASE,'output':str(OUT)}))
