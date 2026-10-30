Prepare the official agy Linux-arm64 artifact for Phase8/B10 without running an installer or changing a production CLI pin. The local-only qualifier verifies the vendor SHA512, bounds gzip/tar inspection, refuses unexpected entries/links/modes/ELF architecture, and checks source identity again after inspection.

The new Phase8 report records the actual Google1.4.10 download and its complete candidate inventory. The production tree hash, runtime version and Phase6 image/helper integration remain open.

Validation: AST/literal selector and reserved-name preflight, Ruff check/format, strict mypy GREEN. Frozen Linux tests and integrated review pending; draft is not merge-ready or Phase8 acceptance. Existing provider foundation/gate evidence is retained without replay.
