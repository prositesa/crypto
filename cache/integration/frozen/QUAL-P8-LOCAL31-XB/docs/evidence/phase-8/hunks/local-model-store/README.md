# B14 local model-store consumer — patch preparation

These four patches are for Root review against `5c86add12a3bc9b802e8cff1b64d367f80358005`.
They have not been applied to actual source. The branch carries only these artifacts and HANDOFF.
No production model-bundle approval is supplied: `_APPROVED_MODEL_BUNDLES` is empty.

The consumer uses a held read-only regular descriptor (one link, exact size and stable metadata),
a reviewed explicit bundle pin and an injected existing `Clock`. Before any I/O, the model and
pin must match its closed approval table. The fixed model names are `llama3.2:3b` and
`qwen3.5:2b-q4_K_M`. The caller cannot choose a store path, parser or sink.

The existing verifier gains a private optional record tee and bounded held-descriptor entry.
Its original public `verify_bundle(path)`, CLI, `_stream`, `_check` and returned no-effect
report are unchanged. The original 29 refusal codes and mutation snippets remain. New tee
limits use a separate `StreamAdmissionError`. No second tar/JSON/model parser is added.

The new consumer writes numbered files into root-owned `0700` quarantine under the fixed
`/data/brain/model-staging`; archive names are mapping data only. Nothing reaches the live
store until complete canonical gzip/tar/vendor/model verification and source custody checks.
It rehashes each staged file, fsyncs it, assigns UID/GID 1109 (`ai-ollama`) and data mode `0600`,
and publishes content-addressed blobs before the exact registry manifest. Live directories
are `1109:1109 0700`. Atomic `link` then removal of the private staging link supplies no-replace
publication; `EXDEV` refuses without copy fallback. Existing files must have identical verified
bytes and metadata and are fsynced before idempotent success. The manifest is never deleted as
rollback. Failures preserve the original exception and bounded cleanup/publication debt;
`MANIFEST_VISIBLE_DURABILITY_UNKNOWN` cannot become a successful receipt.

This is a synchronous library, without a command-line entry or server start/stop. The original
Root invoker must provision fixed roots, install this verified module closure, supply the
existing Clock and original deadline, quiesce Ollama and every other UID1109 store writer,
and authorize any production pin. UID1109 owns the live store; descriptor checks and the
exclusive lock do not prevent that same UID from mutating names. The receipt is a point-in-time
storage measurement. CLI512MiB intake, IMAGE wiring, server deployment/activation, replacement
of a different manifest and rollback policy remain held and unchanged.

## Exact LF identities

| Target | Before | After | Patch SHA256 |
|---|---|---|---|
| `scripts/deploy/verify_ollama_model_bundle.py` | `4ad5f6db2c30f59a73f06ecdc751678a51d0ff3d5b05d46f4f42c97abefcc375` | `2a763387bd05741fa7df617b1fa5c273a8a90c81fab7a6185cae410ff9142718` | `b0167099a7fd0f2a4d0632b6f8ed9b9d0dbc39154f9336f03b7ff70ff76c6fef` |
| `scripts/deploy/ollama_model_store.py` | `None` | `25850c8cc987dd6e9d217f04bffb4f59fbd5f726f7ec7fd3e984ab4752444a07` | `e88fbaaccb0bb7546dd491ccb7d42ddeb5f31d94a12d5404ea0e888f1aa44f1a` |
| `tests/unit/deploy/test_verify_ollama_model_bundle.py` | `e8be4c19c87880b69e92e5c5b7c9f11f62e5a6dc5e25abaf98d6151303158573` | `ea2fbb94928af623c1fd623c027ba904a8e0d4cd39a9c1bfff9ee836c6b2804f` | `5fb51351c53dbc47680805cfd67b45dfb6fb710c08489986e0f5395a32822d10` |
| `tests/unit/deploy/test_ollama_model_store.py` | `None` | `df0ed99851f5ed8a96107420d3cc7b702fb1c477e7aa3296cf7a9c0ce722ea85` | `ac8fa6cdf210bf3aaf36b9022cb0cf6295b24c6a231b19b0df64f76711e31d61` |

## Checks and acceptance

Ruff and strict mypy are static checks only; no product import, test, Docker or provider run
was performed on Windows. The original verifier test definitions are retained unchanged.
New tests cover both models through the optional tee, exact bytes and unchanged default report,
read-only FD/one-link input, pin refusal, deadlines, partial cleanup and original-exception debt.
Five actual filesystem transactions are in the explicit supplemental Linux root mode:
`python -I tests/unit/deploy/test_ollama_model_store.py --native-model-store` after applying the
patches. This mode has its own directory bootstrap and uses `/root` temporary directories;
ordinary pytest does not silently skip or attempt root-only installation cases.

All runtime is **UNRUN**. Production approval rows remain empty. Root review, the complete
original/new verifier and consumer tests, supplemental native root cases, actual bundle pins,
held-owner integration and final phase acceptance are still required. The scratch/evidence
record is `.cache/phase8-kimi-assignment-20261106/continuation-20261117/local-deploy/source/`.
