# Phase 5 predecessor pull requests

PR216 merged as `69fb46ff018bab8633c30f0655b872ad8afbe1c3`; its accepted source and exit facts are in report.md and phase-exit.json.

The following outcomes were observed on GitHub. Closing a superseded topic preserves its branch history; it does not claim that its exact head was merged.

| PR | Disposition |
|---|---|
| [#91](https://github.com/prositesa/crypto/pull/91) | MERGED; observed with PR216 integration. |
| [#153](https://github.com/prositesa/crypto/pull/153) | MERGED; observed with PR216 integration. |
| [#155](https://github.com/prositesa/crypto/pull/155) | MERGED; observed with PR216 integration. |
| [#165](https://github.com/prositesa/crypto/pull/165) | MERGED; observed with PR216 integration. |
| [#167](https://github.com/prositesa/crypto/pull/167) | MERGED; observed with PR216 integration. |
| [#174](https://github.com/prositesa/crypto/pull/174) | MERGED; observed with PR216 integration. |
| [#181](https://github.com/prositesa/crypto/pull/181) | MERGED; observed with PR216 integration. |
| [#210](https://github.com/prositesa/crypto/pull/210) | MERGED; observed with PR216 integration. |
| [#211](https://github.com/prositesa/crypto/pull/211) | MERGED; observed with PR216 integration. |
| [#213](https://github.com/prositesa/crypto/pull/213) | MERGED; observed with PR216 integration. |
| [#216](https://github.com/prositesa/crypto/pull/216) | MERGED; observed with PR216 integration. |
| [#83](https://github.com/prositesa/crypto/pull/83) | CLOSED as superseded after full source-goal containment and [successor/proof comment](https://github.com/prositesa/crypto/pull/83#issuecomment-7285174063). |
| [#87](https://github.com/prositesa/crypto/pull/87) | CLOSED as superseded after full source-goal containment and [successor/proof comment](https://github.com/prositesa/crypto/pull/87#issuecomment-7285171841). |
| [#149](https://github.com/prositesa/crypto/pull/149) | CLOSED as superseded after full source-goal containment and [successor/proof comment](https://github.com/prositesa/crypto/pull/149#issuecomment-7285169839). |
| [#160](https://github.com/prositesa/crypto/pull/160) | CLOSED as superseded after full source-goal containment and [successor/proof comment](https://github.com/prositesa/crypto/pull/160#issuecomment-7285167730). |
| [#162](https://github.com/prositesa/crypto/pull/162) | CLOSED as superseded after full source-goal containment and [successor/proof comment](https://github.com/prositesa/crypto/pull/162#issuecomment-7285165147). |
| [#164](https://github.com/prositesa/crypto/pull/164) | CLOSED as superseded after full source-goal containment and [successor/proof comment](https://github.com/prositesa/crypto/pull/164#issuecomment-7285163288). |
| [#171](https://github.com/prositesa/crypto/pull/171) | CLOSED as superseded after full source-goal containment and [successor/proof comment](https://github.com/prositesa/crypto/pull/171#issuecomment-7285072665). |
| [#180](https://github.com/prositesa/crypto/pull/180) | CLOSED as superseded after full source-goal containment and [successor/proof comment](https://github.com/prositesa/crypto/pull/180#issuecomment-7285176283). |
| [#188](https://github.com/prositesa/crypto/pull/188) | CLOSED as superseded after full source-goal containment and [successor/proof comment](https://github.com/prositesa/crypto/pull/188#issuecomment-7285070444). |
| [#169](https://github.com/prositesa/crypto/pull/169) | CLOSED after its original clarification was published in a7568cd697c80dd9e7c8875067a3d29e24878c02; [adoption/proof comment](https://github.com/prositesa/crypto/pull/169#issuecomment-7285360337). |

## Independent work preserved

These branches contain additional shared/P6/deployment/diagnostic work that was not proved fully contained. They remain open for their actual owner to reconcile; their old P5 names do not establish a remaining P5 acceptance failure. No partial branch or unmerged work is discarded.

| PR | Remaining independent scope |
|---|---|
| [#179](https://github.com/prositesa/crypto/pull/179) | AnyIO preparation branch has additional missing tracked diagnostic fixture/controller snapshots plus changed sync_state/observer/Gate work beyond PR188's adopted release goal. Full broader goal unproved; preserve for shared/P6 owner, not a demonstrated remaining P5 acceptance gap. |
| [#177](https://github.com/prositesa/crypto/pull/177) | Full branch includes shared Gate/sync progress changes and test_brain_worker_parent_death.py absent from M. Preserve P6/worker and infrastructure work; no blanket closure based on P5 Gate progress overlap. |
| [#173](https://github.com/prositesa/crypto/pull/173) | Same shared foundation branch retains worker-parent-death test absent from M and distinct sync/Gate changes; whole goal not proved contained. Preserve for P6/shared tooling. |
| [#159](https://github.com/prositesa/crypto/pull/159) | Crisscross history has four merge bases; union retains substantial non-M P6 deployment/brain-startup and source/test work. P5 native SYSTEM success does not subsume the entire branch. Preserve for P6/source reconciliation. |
| [#157](https://github.com/prositesa/crypto/pull/157) | Four merge bases and substantial deployment/brain-startup source beyond M remain. Current P5 journal-recovery implementation does not prove whole-branch/P6-extra containment. Preserve. |
| [#156](https://github.com/prositesa/crypto/pull/156) | Four merge bases; Source/Cover branch also retains non-M P6 deployment and other runtime/test paths. Keep the branch and let its actual later owner reconcile unique work. |
| [#134](https://github.com/prositesa/crypto/pull/134) | Four merge bases; native PRIMARY branch includes substantial earlier P6/deploy/other source beyond M. Current order-machine acceptance alone cannot close its whole stored scope. Preserve. |
| [#207](https://github.com/prositesa/crypto/pull/207) | Standalone shared sync pre-status boundary changes both scripts/sync_state.py and its regression file, with no exact current blob match. Full independent sync goal unproved; keep for shared-tool owner. |
| [#217](https://github.com/prositesa/crypto/pull/217) | Active Phase6 startup/portal branch has two merge bases and196 current-absent paths in the conservative diff union. Preserve full Phase6 scope; P5 merge is its prerequisite, not its successor closure. |

Other-phase/data PRs are outside this cleanup. Full-head ancestry was checked explicitly; source-goal containment uses exact adopted blobs/AST or the qualified successor implementation and existing user cancellations. Historical coordination text is superseded by current rules/evidence. No product checks were rerun for these closures or the documentation clarification.

PR169 clarification proof: original head 4930cabc08cd26694e7a8e2f62c8d6fd658f3115; exact resulting file SHA256 ee16791dabcb40f2ee8b0c9dba4cb65097cc1904210bbe89cd5cc0d4a1b7fcdd. All executable module AST is unchanged; actual doc-consumer proof SHA256 523bd64662d63498c063487b1ac7a1719c0df5a1692f84ce92f3c700ccce807a.

Final observed P5 outcomes: 11 MERGED (including PR216) and 10 CLOSED as delivered/superseded. Nine independent shared/P6 branches remain open with their scope preserved above.
