# Train 7b: PR48 47f53d8a3 union on carrier c88fece5f (RELEASED by Root 2026-11-08 01:16 UTC)

Sides archived here before any edit: <file>.base / .ours (carrier) / .theirs (PR48); stage ids in BASES.txt.

- tests/unit/deploy/test_brain_clock_daemon_relay.py and test_brain_status_cancel_native.py: the only hunk is the
  whole-file sha256 pins of deploy/router/brain_clock_probe.py and brain_root_policy.py. The merged files are
  byte-identical to PR48's (merged sha256 bb56970b... and fececfdc..., equal to 47f53d8a3's; the carrier's were
  259b6ddf... and 4c8e9922...), so the pins take PR48's values: they must equal the merged bytes. No other line differs.
- tests/unit/deploy/test_wrappers_static.py: the hunk is one README phrase per side. The merged deploy/router/README.md
  contains BOTH phrases ("No image build, router deployment, official CLI download, provider call or sign-in" and
  "not built or accepted"), as do both sides' READMEs, so the union keeps both assertions (nothing dropped).
- tests/unit/deploy/test_image_context.py: git rerere replayed the recorded train-7 resolution; the only change against
  the carrier is the brain_clock_probe.py pin -> bb56970b (the merged bytes). brain_account_operations.py pin
  fa50336b... equals the merged file's sha256 (checked).
- docs/HANDOFF.md: main's version (train rule).
No product file conflicted; no assertion, deadline, custody or schema line changed beyond the pins and the kept phrase.
