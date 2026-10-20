# Runtime clock hooks: independent finite API review

Closed with no finite design or migration-plan blocker at API `127d1c7d` / MD `9cd4ca0b`, plan `d86334c3` / MD `9d79c5d7`. The full first proposal/plan and exact final amendments were read. All30 API pins, current plan read pins and14 existing owned test pins were rehashed; two proposed new paths remain absent. Root claim, sync and adoption still precede implementation.

Both concrete concerns are resolved in the final contract. A valid manual store invalidation immediately publishes owner control before epoch, restart-books, fresh clock readings or mirrors. Changed-epoch maintenance likewise controls owner first; aftermath is mirrors-only, preserving one happy-flow publication and invalid-empty refusal. Direct failure controls are required. This creates no combined atomic all-source transaction.

Preserve original `MarketConfig.clock_policy`, including valid differences from read policy. Strictly validate BOTH original read settings/nested policy and original configured policy before any replacement or default repair, then construct detached effective settings before BOTH transport factories. HC11 explicitly covers valid differences, unchanged nonpolicy values and paired-default/native corruption on either original.

The eleven-source cutset, core-free L0 ports, one cached actual refusal handler and native stored client/signer guards are coherent. Stale has separate accounting and completion-anchored5/10/20/40/60 backoff; mixed stale rounds retain historical installs without successful-round credit. Hub reuses the actual meter/window. Native market/signing and legacy Hub rounding remain distinct. Current standalone lifetimes stay bounded; combined financial lifetime remains later work.

Sixteen exact test paths include two new modules. Native measurement/CAS tests must preserve original oracles and cannot accept missing-argument negatives, raw samples or fabricated reports. The historical1ns ceil control is explicitly an untrusted readonly arithmetic unit; reachable owned boundaries and the500000ns minimum require actual probes. The accepted service module remains unedited, with reruns justified by changed source.

The companion's62 helper/120 source consumer modules are static planning metadata, not dynamic completeness or collected counts; this reviewer did not re-enumerate all its edges. No product/test, Docker, network, Git, HANDOFF or memory execution/change occurred. No ENTRY, source authority, full temporal coverage or R11 acceptance is claimed. Exact previous review bytes are preserved in `runtime-clock-hooks-review-history/design-c69de711/`.


## Frozen source review

Source reading is closed with no blocker at final11 freeze `c1fec305`; test/runtime review is pending. Full first diffs and final deltas were read. The root-found runtime facade mismatch is corrected, and the reviewer-found stale retry gap now uses one private scheduler operation marker while keeping actual timestamps and old physical-error anchors. Original public/read settings are checked before overrides/resources. No source-only finding is mislabeled an executed test RED.

Independent raw-byte checks preserve103 old functions across signer/client/meter/domain/admin except the three intended admin changes, plus the complete time-probe/error/backoff/Hub split-floor helpers. Market inner math differs only by the required collaborator name. Actual all11 Ruff/format/full strict-mypy pass receipt `f1a7e0ad` was read; the first static RED is retained. No product/helper/test was executed by the reviewer. Exact prior design bytes remain under `runtime-clock-hooks-review-history/design-9f46bff3/`.
