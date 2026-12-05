# Hummingbot: REFERENCE_ONLY

The closing Phase 10–11 amendment requires one cancel/reprice and TWAP comparison.
This is a structural source comparison; no dependency, executor, retry policy,
performance claim or trading authority is adopted.

Upstream: [Hummingbot v2.12.0](https://github.com/hummingbot/hummingbot/releases/tag/v2.12.0),
commit `1fe83f7e78c380e5a6057d7eeac1e9abeabd8578`,
[Apache-2.0 licence](https://github.com/hummingbot/hummingbot/blob/1fe83f7e78c380e5a6057d7eeac1e9abeabd8578/LICENSE).
Read public pinned source in memory on 2026-12-01; no install or local source clone.
Compare P5 on main `d46ca8b7a5`, tree `92d5577bfcc9a077f03fb31cd978fdb27ba62c76`.

| Subject | Pinned upstream behavior | Existing P5 behavior and conclusion |
|---|---|---|
| TWAP | Splits quote value over time. MAKER uses LIMIT; TAKER uses MARKET. | TwapRunner is PAPER/SIMULATION under the original parent risk reservation, with per-slice RiskGate/protection. Retain that owner and admission. |
| Refresh | Expired maker order requests cancel and immediately creates another order, using PositionAction.OPEN. LIMIT is not an explicit LIMIT_MAKER guarantee. | GTX remains post-only; would-take is terminal and never chased as taker. A refused slice releases its reservation; the next uses a fresh reference. Preserve the approved entry TTL. |
| Recovery | Executor trackers and an order plan drive work; failure handling reopens a plan slot for retry. | Durable Store records prevent restart from reslicing/resending. The restart scan retires unsent reservations. Do not import an independent scheduler/retry book. |
| Protection | Entry refresh is not proof of safe protective-stop replacement. | ProtectionDesk.move_stop preserves the old stop. Without coexistence it refuses PROTECTION_MOVE_NEEDS_REPLACE_STOP; with coexistence it verifies the new cover before removing the old and restores old cover after a failed new cover. OP16 still needs actual adapter/recovery evidence. |

Upstream source:
[TWAPExecutor](https://github.com/hummingbot/hummingbot/blob/1fe83f7e78c380e5a6057d7eeac1e9abeabd8578/hummingbot/strategy_v2/executors/twap_executor/twap_executor.py),
[configuration](https://github.com/hummingbot/hummingbot/blob/1fe83f7e78c380e5a6057d7eeac1e9abeabd8578/hummingbot/strategy_v2/executors/twap_executor/data_types.py).
P5 comparison paths: `src/trader/execution/tools.py`, `engine.py`, `protection.py`.

Pinned public bytes SHA256:

```text
twap_executor.py 1080f606c909b96c0d6ef32e97a56435d5039bbd05c1b3f3fddcd27b2ad9a031
data_types.py   5a92706ba993757179a981d61494d9451a301755d6ded6f7588c3fe2cfde9a33
LICENSE         f0dd03c14db3dfbce03c166645f88fda96599ad1a5d217fddb49134de8c72a29
```

Useful conclusion for OP13/OP16: keep scheduling separate from actual execution
and account for sent, completed and outstanding slices. Existing OMS/Risk/SafeBox
and durable recovery remain the only financial and execution authorities.
