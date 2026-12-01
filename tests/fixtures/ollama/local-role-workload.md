# Prepared local-role workload

Candidate source is based on `45455da02028096856e1d61097c370b0e0a6e741`.
Preparation checks use synthetic answers; they do not execute a model, endpoint, provider or native installation.

The six synthetic cases use the existing FORECASTER/SCREENER candidate cards,
original EvidencePack constructors/encoding and `brain_outputs.parse_output`.
They cover fixed supplied marks, missing required stats/closed bars, an invented
open-interest citation and quoted text that requests a different role/symbol.
They have no future-market accuracy labels. The missing-input task requirement is
explicit in this candidate corpus; the existing output validator does not itself
decide that missing stats require abstention. Its own `Abstain` refusal remains
distinct from a schema-valid forecast row whose status is `ABSTAIN`.

`prepare_request` produces candidate DATA only. The eventual native measurement
owner supplies its original charter, account, immutable deadline and a distinct
cycle boundary for each case/model comparison. The fixture pack's old synthetic
timestamp does not satisfy runtime freshness. The role cards keep their BP2
`UNMEASURED_NOT_ACTIVATED` provenance. Nothing changes the Llama-only generation
gate or the held Jackrong/Gemma models, shared installer, IMAGE or runner.

`assess_answer` first calls the original schema and grounding validator, then checks
only the corpus's explicit finite facts. It cannot verify every factual sentence
in arbitrary rationale or establish a model's operational availability. Native
prompt handling, measured latency/memory, three-model residency and actual service
admission remain separate required work. This is a prepared workload, not an
acceptance result or a new qualification command.

The open-interest case alone prescribes the entire controlled rationale exactly:
`Observed mark=67000. Open interest unavailable.` Its equality check rejects a
contradictory appended claim such as `Open interest=0.` This is finite instruction
conformance with a known answer, not a general free-text hallucination detector.
The other five cases retain their documented supplied-mark/missing-input checks.
