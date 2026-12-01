# Claude raw-ELF row for the common CLI bundle builder

Status **ADOPTED IN ISOLATED CANDIDATE / STATIC C0 / RUNTIME OPEN**. P6 explicitly
released the bounded handover, implemented at bc1fd899d9888173411f792d22b8155ccb1f1192
and integrated with current main at09721447f57c4b148ebf88680e5c348e48e33582. Original
proposal patches below retain their source identities; application/raw-LF/contextual-test
facts are in manifest.json and static-76b967. Installer/approval/IMAGE/default ARM paths
are unchanged. Runtime, fresh two-build proof, installed measurement and phase acceptance
remain OPEN; public input hashes alone do not supply them.

## Exact patch order

1. Compose the owner-approved common builder file from P8 commit 6851d620c1cb0f707706c2c39c8e7510be3f3745,
   Git blob 724334fbaf32cc297da733ae228a59bb9449d585. The corresponding existing
   P8 direct tests are blobs 87de0c1287a15e432f20bf385d4b4cd6e740e97e and
   fa00e6511ac61a7d45397646b984b4d1845d4ee6. This proposal carries only the Claude
   adapter patch on that file, without transferring a whole P8 lane or its private Ollama installer.
2. Review `claude-common-builder.patch` and `claude-direct-consumers.patch` using the
   P6 direct-consumer base b6cd1378c8caf11f3ba8ab87b9e88a9e9ecb3c12 and preserve
   its successors by exact hunk. The patches do not need the old P7 or P8 branch as a merge parent.
3. `claude-builder-handover-tests.patch` ports the real builder tests handed over
   from d7b610564e. It retains vendor/schema/ELF/path/symlink/open-race/output
   guards, canonical tar/inventory and both real profile bindings. The candidate
   mode assertion reads generated output. The old test's IMAGE-source AST mirror
   is superseded by that assertion and the existing actual IMAGE mode controls.
4. After checked consumer cutover, remove the two old CLI entry points
   `scripts/deploy/build_claude_bundle.py` and `scripts/deploy/verify_claude_bundle.py`.
   The proposal leaves that retirement to the owner transaction. The existing
   `verify_bundle` remains the sole verifier of admitted bytes. Inventory/report
   references to historical tools may keep their original evidence identities.

## Adapter contract

`build_bundle("claude_cli", artifact, output, source_manifest=original_vendor_json)`
and `--provider claude_cli --manifest ORIGINAL_JSON --artifact ELF --output BUNDLE`
admit the one approved Claude 2.1.292 Linux ARM64 ELF. The original raw vendor JSON
is required and its hash is recorded. The size and SHA256 are independent of the
manifest. No caller pin, version, URL, extra provider input or approval is accepted.
The common implementation reuses the same protected read, ELF checks, tree codec,
sorted canonical USTAR, gzip wrapper and exclusive durable output. The common CLI
reports the closed OUTPUT_EXISTS reason on an occupied path.

The original envelope is `trader.cli-bundle.v1`, with `artifact/claude_linux_arm64`
then `manifest.json` as regular USTAR members, mode 0644/UID 0/GID 0/mtime 0.
Canonical JSON retains the old complete field set and LF. Logical tree file mode
0555 and candidate IMAGE tree rows bin 0755 and bin/claude 0555 remain. The old
source JSON hash is a material input to the approved tar identity. Re-encoding it
can change the tar even with identical metadata. The candidate tree digest is
produced DATA and actual Root measurement still controls the published decider pin.

## Real consumers and qualification impact

| Consumer | Exact scope |
| --- | --- |
| `tests/unit/deploy/test_brain_cli_install.py` | Shared CLI builder produces the original synthetic Claude fixture. Actual `brain_cli_install.verify_bundle` evaluates the same attached approval. The current malformation, gzip, tar, PAX/GNU, artifact, ELF, typed binding, privilege and physical staging/cleanup cases stay. |
| `tests/unit/deploy/test_brain_cli_bundle_properties.py` | Replace the disappearing offline parser with an independent bounded stdlib gzip reference on exact approved synthetic tar bytes. Keep arbitrary bytes/tar/manifest bounds, compressed perturbations, all deflate levels, suffix refusal and no file effects. |
| `scripts/linux_si9_root_control.py::_brain_cli_fixture` | Use the common builder to make the existing synthetic artifact and derive its one explicitly synthetic approval row. The actual Root child applies the original verifier. The approved vendor fixture reads the original sealed courier bytes and uses original IMAGE approval. It holds its compressed SHA and uses no builder. |
| `scripts/linux_gate.py` and `tests/unit/scaffold/test_linux_gate_router.py` | Replace two retired public source paths with the common builder in the CLI pack. Register the actual fixed stdlib top-level imports in the existing captured-module loader. On b6cd and 4d neither old builder nor verifier is registered, so their synthetic loader rejects before building. The approved vendor path omits this loader. |
| `scripts/linux_cli_install_control.py` and `tests/unit/scaffold/test_linux_cli_install_control.py` | Refresh only the existing supplemental closed fixture/builder source hashes and the import allowlist names. Other source pins, existing five wheel pins, actual native custody, no default ARM runner change. |
| `deploy/router/brain_cli_install.py` | Existing authoritative parser and file installation stay byte-identical. Its old builder reference describes the historical source of the approved bytes. No policy grant or measured-tree pin is generated by the adapter. |

The common builder imports only the listed stdlib modules. Its lazy Ollama Zstd
decoder belongs to the pre-existing Ollama branch and is never called by the Claude
adapter. Claude adds no downloaded dependency, production call, provider operation,
or role/image change.

The retired offline verifier's active protected checks are covered at the pinned
input boundary by the original verifier's exact tar identity and the existing
external-input tests. The port retains rejecting altered compressed/tar data even
when it is syntactically valid. Retain the old d7b610564e verifier tests in Git
history as reference. During integration review, carry over any genuine external
negative the current corpus misses, with a measurable refusal path. Preserve the
exact original artifact digest and tree pins even if local gzip output differs.

The approved P7-CLOSURE/B10-TWOBUILD amendment requires one fresh two-build proof
after this producer change. On the official Linux x86 path, use the retained,
independently pinned original vendor ELF and raw manifest once in each exclusive
output build. Validate each output through the unchanged original
`brain_cli_install.verify_bundle(data, "claude_cli", "2.1.292")`, compare its
uncompressed USTAR length 250808320 and SHA256
`ba65b816a32aa7538de48768295524650b886cb50a55d8c74c52438d0285d576`, and compare
the candidate installed tree digest
`4e07572b4c67375cb0821c15dd042fcc62e9f2102a02c0113c0e035830725238`. The same-image
new builds must agree. Cross-zlib byte comparisons use tar identity, retaining the
original approved courier as the actual native input. Historical 0eb40fd6b4
two-build evidence remains bound to the old producer. No artifact was read here.

Qualify affected P7/P8 direct build controls and the two mutated consumer packages,
the closed native admission and its scaffold tests, and required file-I/O and
importers, through the official pre-gate/selected x86 B/A. Use the existing
`brain-cli-approved-installed` on test2 after matching x86 proof. No whole replay
of legacy native55 or the prior P7 causal campaign. Retain the archived scoped S1
late-created and S2 drop-tar kills until their actual accepted inputs change.
Builder/fixture cutover affects S2's killing fixture, and install_tree also changed
in 93e61359. If no exact current kill already exists, do one causal B/x86 pair
using the existing node
`tests/unit/deploy/test_brain_cli_install.py::test_intake_job_hashes_approved_artifact_once`.
The isolated mutant restores one extra artifact SHA in current install_tree
without changing the installed-tree checks. The intended assertion is exactly
one approved ELF verification hash, with the real install stage stubbed by that
existing node. This proposal executes no test or mutation.
