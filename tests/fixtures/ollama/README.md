# B14 Ollama protocol fixtures — SYNTHETIC

These HTTP protocol samples live outside the CLI S01-S26 corpus.
Neither fixture is a captured provider response or a model inference result.
They are hand-written data exercising the documented Ollama v0.40.3 envelope.
The small answer intentionally does not pass the full forecast schema; Core's
existing semantic validator remains responsible for that separate check.

Reference: official `api/types.go` and `api/client.go` at
`eab97e9f92b9a25c2d52d2cc6c1b1c99bd9fae21` (tag `v0.40.3`). Copies and SHA256
records are in canonical `continuation-20261117/local-adapter/` evidence.

| File | Provenance | SHA256 |
|---|---|---|
| synthetic-generate.json | SYNTHETIC; generate envelope with literal counters | `0c566eddcb26af0cac572b923e0772ccda159819606dabf2e3c2abed41cee13a` |
| synthetic-tags.json | SYNTHETIC; reported inventory, no installation proof | `781011f0a91b78d7003008dc19fe0a9b5c2b4b5a620635f21741bfa3a8e6e192` |

Native captures, actual service/model installation, O3 speed/RSS/thread choices,
Core integration and complete Phase 8 acceptance remain open. No endpoint or
model was executed to create these fixtures.
