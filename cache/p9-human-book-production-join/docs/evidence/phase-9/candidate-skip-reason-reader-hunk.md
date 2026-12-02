# Phase 9 candidate skip reason and journal reader compatibility

**OPEN. Rollback HOLD.** PR31's candidate gate records `EPISODE_TAKEN` when an earlier horizon has already claimed the symbol's episode. The record remains `CANDIDATE` version 1. Keep this writer out of production until the shared journal and release owners demonstrate reader and rollback compatibility on the integrated source. [Candidate gate](../../../src/trader/agent/brain/candidates.py#L311) · [Record schema](../../../src/trader_domain/brain_records.py#L827)

| Source inspected | Commit | Reader revision | brain_records.py Git blob | brain_ensemble.py Git blob | Reads EPISODE_TAKEN |
| --- | --- | --- | --- | --- | --- |
| main | `de8d013aa9655bcf3d668f3bf126c43a35b3dc35` | 7 | `9996f81d442665d7910aacdc557653a39535df27` | `3f616d4f9a3a488d41f612ee1f084007787a20c5` | No |
| Integrated PR31 | `434b293d201c7929b4199b09962afdee20832ed8` | 7 | `9996f81d442665d7910aacdc557653a39535df27` | `4858d176607f45a5d29f3f5273a8b9c9dbc28fee` | Yes |
| PR217 | `15b8ee34d8db6b9c9d300418427f22fcad6451a0` | 8 | `7de48ec0fc219bcfba1f8dd4b5b12887b37d7572` | `212643d6414d75976fd51119b0c64d30a15ccbc7` | No |

`CandidateRecord.skip_reason` is validated against the closed `SkipReason` enum. All three implementations calculate `record_capability_sha256()` from the reader revision and the sorted record kind/version pairs. The skip-reason values are outside that calculation. Consequently main and integrated PR31 advertise the same capability for different readable records. PR217 already uses revision 8 for installation observation and version status consumption. [PR31 reader capability](../../../src/trader_domain/brain_records.py#L1678) · [PR31 skip reasons](../../../src/trader_domain/brain_ensemble.py#L640)

The shared journal owner must reconcile PR31 with the current PR217 reader and its consumer. Before release, prove restoration of existing records and of a persisted `EPISODE_TAKEN` row on the intended successor. Exercise the actual release or rollback admission with a reader that lacks the added value and show it refuses to activate that reader against such history. Keep the writer held until both results are linked to the exact integrated source.

The original proposal remains in Git at `16c0a7144989aaa9ce68701e051dbc71c0f7cfd0`, path `docs/evidence/phase-9/candidate-skip-reason-reader-hunk.md`.
