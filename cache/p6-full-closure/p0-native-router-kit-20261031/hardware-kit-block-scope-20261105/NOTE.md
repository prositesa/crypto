# P0 kit: block-scope wrappers (Claude 85437152, 2026-11-05)

The user ran the original `hardware-kit/01-setup.rsc` with `/import ... verbose=yes` on RouterOS 7.25.
It stopped at line 11 with `Script Error: P0_UPLOAD_EXACT_IMAGE_FIRST`, although the image was present:
`:put [/file/get [find where name="nvme1/trader-p0-0.1.0-arm64.tar"] size]` printed 152995840 just before.

Cause: `/import` runs each top-level line in its own scope, so `:local tar` on line 10 is gone on line 11.
Lines 1-11 only read; nothing was created (no directory, veth, mount or container).

Fix: each `*-block.rsc` here is `{` + the ORIGINAL file bytes unchanged + `}`. The originals and their
KIT.json hashes are untouched in `../hardware-kit/`. The wrapper adds only one scope, so the `:local`
variables persist through the whole script.
