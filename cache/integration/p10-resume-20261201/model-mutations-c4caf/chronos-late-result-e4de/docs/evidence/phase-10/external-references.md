# Phase 10 external components

| Project | Disposition | Delivered evidence and remaining obligation |
|---|---|---|
| Hummingbot | REFERENCE_ONLY — comparison complete | The pinned cancel/reprice, maker and TWAP comparison below is the P10 deliverable; no source, dependency, runtime or second OMS is adopted. |
| TA-Lib | OPEN — approved test-only oracle | No actual comparison oracle, generated golden or pinned test dependency was found in P10 or the preserved P12/P13 tests/locks. Hand Fraction indicator/seed tests are not TA-Lib evidence. Formula, seed, warm-up, gap/NaN/short-history and prefix-invariance comparison remains required. No runtime dependency is approved. |
| FinBERT | REQUIRED — integration/licence OPEN | The new domain/intel sentiment modules and direct tests implement the classifier port, causal selection, quarantined output and an optional synchronous local-only CPU engine. No weights/runtime or production consumer are installed; supervised classifier transport remains OPEN. The selected weights' noncommercial/share-alike terms require a compatible-use disposition; Apache code licensing does not settle that row. |
| Chronos-Bolt Small | REQUIRED P10 build — runtime OPEN | The new domain/intel forecast modules and direct tests implement cycle-bound forecast DATA and an optional local-only CPU adapter. Exact local config and complete runtime locks, installation and measured native inference/RSS remain OPEN. P12 baseline comparison/removal remains nonblocking. |

The closing `SIMPLIFY-P10-P11-20261126` amendment requires one Hummingbot comparison and the TA-Lib test-only indicator comparison. An OPEN row is not phase acceptance or NOT_SELECTED.

Hummingbot source: commit `9af100d6822da7d2d0291a906c730ef172284ee2`, Apache-2.0. Reuse canonical `.cache/external-components-20261107/hummingbot-20261108/current-p5/reuse-assessment-v1/PRIMARY_MODULES.json`: the five saved primary module hashes were rechecked; the original licence remains at `current-p5/primary/LICENSE`. `CONCRETE_REUSE_DISPOSITION.json` SHA-256 is `9a6e29fe69a0ea53a16e55f7f148ce94e03f5c7d36b17d40ef854bb08ae226d3`. This is source research, with no download or installation in this continuation.

| Subject | Pinned upstream observation | Project comparison and consequence |
|---|---|---|
| Strict post-only | [`OrderExecutor.get_order_type`](https://github.com/hummingbot/hummingbot/blob/9af100d6822da7d2d0291a906c730ef172284ee2/hummingbot/strategy_v2/executors/order_executor/order_executor.py#L276) maps maker/chaser to LIMIT_MAKER. [`TWAP config.order_type`](https://github.com/hummingbot/hummingbot/blob/9af100d6822da7d2d0291a906c730ef172284ee2/hummingbot/strategy_v2/executors/twap_executor/data_types.py) maps MAKER to ordinary LIMIT. | `src/trader_domain/exec_plan.py::_entry_tif` retains GTX and its TTL; `_entry_quote_matches` refuses a touching/crossing quote. A strategy name containing MAKER is insufficient evidence of post-only. Retain the actual venue post-only form for OP13 normal entries. |
| Cancel and reprice | [`OrderExecutor.renew_order`](https://github.com/hummingbot/hummingbot/blob/9af100d6822da7d2d0291a906c730ef172284ee2/hummingbot/strategy_v2/executors/order_executor/order_executor.py#L321) waits for cancellation before replacing. [`TWAPExecutor.evaluate_refresh_orders`](https://github.com/hummingbot/hummingbot/blob/9af100d6822da7d2d0291a906c730ef172284ee2/hummingbot/strategy_v2/executors/twap_executor/twap_executor.py#L103) cancels and creates in one pass. | `src/trader/execution/tools.py::entry_result` treats GTX would-take as terminal no-fill. Under MAKER-ENTRY-LIVE-20261127 an unfilled entry is cancelled at TTL and is never chased as taker. Do not copy the refresh/chaser behavior into OP13 entries. |
| TWAP custody | Upstream TWAP divides quote budget across scheduled orders and tracks executed/open amounts. | Existing P5 TWAP is PAPER/SIMULATION only; distinct children share one reservation, each has its own risk/cap recheck, only shrink, wait for protection and never reslice on restart. Reuse that execution authority; no measured gap justifies a second engine. |
| Slippage and reducing exits | Upstream scheduling/refresh behavior does not establish this product's slippage or emergency policy. | `src/trader/execution/tools.py::check_entry_cap` checks each IOC/FOK child before storage; its `cap_applies` excludes reducing/protective/emergency actions. OP16 keeps those reducing paths. Pump/SURE composition and normal-entry GTX selection remain actual implementation obligations, not conclusions supplied by this reference comparison. |

Existing local controls identifying the intended behavior, without a fresh test claim:

- `tests/unit/execution/test_plan.py::test_post_only_refuses_equal_and_crossing_opposite_quote`
- `tests/unit/execution/test_execution_tools.py::test_gtx_would_take_is_a_terminal_no_fill_and_never_a_taker`
- `tests/unit/execution/test_execution_tools.py::test_gtx_rests_with_its_ttl_and_a_crossing_gtx_is_never_sent`
- `tests/unit/execution/test_execution_tools.py::test_twap_sends_each_slice_once_and_protection_covers_after_each`
- `tests/unit/execution/test_execution_tools.py::test_twap_price_band_race_is_never_retried_and_the_next_slice_reprices`
- `tests/unit/execution/test_execution_tools.py::test_twap_crash_at_cp_t_never_resends_or_reslices`

The comparison closes the Hummingbot reference obligation for Phase 10. It neither extends TWAP to LIVE nor substitutes for P10's native runtime, risk, protection, final-train or deployment evidence.

Model source coordinates are explicit and do not attest acquired bytes:

| Component | Immutable coordinates | Primary licence/provenance and remaining fact |
|---|---|---|
| ProsusAI/finbert weights | Revision `0bc2ac10dda6929bcb1f77ccc43c7ec5c424f031`; `model.safetensors` 437,965,908 bytes, SHA-256 `e5897858ff819aad7629b96ce521ae5477952d03634ef5dd30ed2d76357a9f00` | The [model card](https://huggingface.co/ProsusAI/finbert) identifies CC-BY-NC-SA-4.0 weights; the linked Apache-2.0 source code has a separate licence. English labels are positive/negative/neutral in that order. Canonical `p10-local-brains-20261201/finbert-discovery/PRIMARY-METADATA.json` preserves the primary metadata. Tokenizer/runtime asset locks and compatible licence disposition remain OPEN. |
| amazon/chronos-bolt-small | Revision `772f3d25d38aec6d914c8949dab4462e2d46f5d8`; `model.safetensors` 190,888,824 bytes, SHA-256 `06a6a19bbe74bc10a9cd193bd4bf2bf638ae07f7e0d51653ae7ab8ea968a21dd` | The [model card](https://huggingface.co/amazon/chronos-bolt-small) declares Apache-2.0. Local verified config SHA-256 remains required before loading; metadata is not native runtime proof. Canonical `p10-resume-20261201/chronos-prep/manifest-provenance.json` preserves primary metadata. |
| chronos-forecasting | Version 2.3.2, source `0aba28e9360b6355d5a919596c90b16c25939f02`; wheel SHA-256 `0f0d9a1972f252d6cf584b9fa749bd1b389b3c1cf05a889c4130cb10652c2117` | [Official source](https://github.com/amazon-science/chronos-forecasting/tree/0aba28e9360b6355d5a919596c90b16c25939f02), Apache-2.0. The adapter requires CPU Torch 2.9.1+cpu and the caller's qualified architecture-specific runtime manifest. Full transitive wheel/license locks and router A72 execution remain OPEN; no dependency group or default installation is changed. |

No model inference, quality, performance or RSS result is inferred from injected-port tests. FinBERT's output remains tainted evidence before the large brain consumer. Chronos remains data for discussion; its P12 metrics, horizons and seasonal periods must be fixed before observing evaluation outcomes.
