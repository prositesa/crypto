# Cache-only H4 native pack harness

Status: implementation awaiting independent source review and a bounded native
validation. No harness command, Docker container, pytest process, or mutant has
been executed during implementation. AST parsing and built-in compilation are
syntax checks only. They are not validation of runtime behavior or H4 credit.

The old `P4-H4-ASSEMBLED` b909 source is deliberately not an execution target:
its known GLOSSARY, venue/scope and standalone golden failures must first be
closed. Preserve that archive and all old gate results. Rebind each catalogue
to the root-approved corrected immutable archive before preparing a bundle.

## Execution boundaries

`host.py prepare` verifies the external Git archive, every source input and the
catalogue pins, statically builds each READY exact edit in memory, and freezes
four scripts plus the catalogue and manifest into a new bundle. It imports the
pinned gate implementation to check its API. It starts no container or test.
The root supplies an existing immutable image ID; no image build or pull exists.

`host.py run` must be invoked from the frozen bundle itself, with its explicitly
reviewed bundle SHA256. It uses the unchanged frozen `linux_gate.ContainerSpec`
and `run_container` APIs: six shared slots, the gate's uid 1000 and 4 GiB limit,
offline network, read-only `/src` and `/harness`, a new writable `/evidence`, and
the ordinary ext4 `/scratch` volume. Pack timeout is at most 7200 seconds; a
fresh setup/pytest command has its own bounded wait (pytest at most 300 seconds).
Split oversized packs; no ledger, profile, resource or timeout expansion is
implemented. The driver verifies Linux x64, Python 3.14.8, installed lock bytes,
offline editable install, `pip check`, lock verification and installed packages.

Each pack copies the entire source once into private `/work` and installs once.
Every unique selector/target group first gets a fresh-process green baseline.
Every READY mutant then gets one fresh Python/pytest process, one exact source
edit and independent raw log, gate recorder, JUnit and module-origin proof. The
pytest arguments come from frozen `leg_command`; leg B uses UTF8=1, hash seed 1
and the unchanged `gate` Hypothesis profile (500 default examples). Existing
per-test decorators remain effective and are recorded and compared, not edited.
No passing or killed historical result is donated to a new trial.

The driver saves original bytes outside `/work`, hashes the original and exact
mutant, journals the active edit, and restores bytes in `finally`. It compares
the full private source/test/config inventory before the next trial. Imported
project modules must resolve to the exact private source bytes. Private Python
bytecode is removed before a child and forbidden after it. Live leaked child
processes stop the pack. Full mounted source pins are checked before and after.
If a container is killed, only its private copy is lost: the immutable source
was read-only, and byte-exact originals/journal/raw outcomes remain in evidence.
Never continue a partially mutated private copy or overwrite a prior run dir.

## Catalogue and kill interpretation

`catalogue.schema.json` describes `h4-pack-v1`. Runtime validation additionally
checks paths, current manifest hashes, unique scoped anchors and real named
primary collection. All rows retain origin-table hash/index and explicit
requirement, description and disposition. BLOCKED/SUPERSEDED/EQUIVALENT rows are
preserved without execution or kill credit. READY is eligibility, not a kill.

`application.scope` is a uniquely qualified lexical function/class name or
null for the entire file. The span includes complete physical source lines
through `end_lineno`, including the final newline and any decorators. One exact
`old` match is required; `new` must change the bytes. Syntax/application errors
are not executable semantic mutants and cannot earn credit.

`tests` selects current frozen tests; `primary_nodes` must name the test
function or parameterized case whose assertion is the causal oracle. All
primaries must actually collect in the green baseline. An empty
`expected_assertion.any_message_contains` array means no extra text filter;
it does not accept arbitrary failure. A nonempty array requires at least one
literal marker in a failed designated primary. Both still require all of:

- actual call-phase `AssertionError` or pytest's `DID NOT RAISE`;
- zero import, collection, setup, teardown, runtime-exception, JUnit or timeout
  errors, with identical baseline/mutant collection and effective settings;
- fresh imported source origins, exact target bytes and complete restore proof;
- independent review of the primary assertion and mutant's causal behavior.

`KILLED_CANDIDATE` is pending that review. `SURVIVED` is zero kill credit;
equivalence needs a separate recorded semantic proof. `UNRELATED_ASSERTION`
and `INFRA` are zero credit. An import failure wrapped inside an outer assertion
is still rejected as infrastructure. A baseline failure stops before any edit.
There is no accepted-ledger exception to a focused green baseline.

`host-result.json` preserves the raw container outcome and source inventory.
`results.json` and per-row artifacts preserve every trial. A completed pack
also gets `host-validation.json`. Host exit 0 means all selected trials ran and
restored with only candidate kills/survivors; it never means H4 acceptance.
An INFRA/unrelated row, failed integrity check or incomplete pack returns 3.
A deliberately injected import-error validation therefore expects exit 3.
Validation packs always record zero H4 credit. No phase/gate GREEN is produced.
Global task-list completeness, semantic deduplication, independent kill review,
the own >=20 genuinely new requirement, and the final full gate remain external
root-owned acceptance obligations.

## Exact command shape after root review and release

These are templates, not commands already executed. Root must substitute the
corrected archive directory, reviewed refreshed catalogue and existing image
SHA256. All paths stay under the canonical CRYPTO tree; bundle and run output
directories must be new and outside the immutable source. Run each pack in its
own private container. Concurrent packs use the existing six slots.

```powershell
$taskRoot = 'C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024'
$archiveRoot = "$taskRoot/linux-archives/ROOT_APPROVED_CORRECTED_ARCHIVE"
$cataloguePath = "$taskRoot/h4-execution/packs/PACK/catalogue.json"
$bundlePath = "$taskRoot/h4-execution/bundles/NEW_REVIEWED_BUNDLE"
$runPath = "$taskRoot/h4-execution/runs/NEW_NATIVE_RUN"
$imageId = 'sha256:ROOT_SUPPLIED_EXISTING_64_HEX_IMAGE_ID'
& C:/Python314/python.exe -I "$taskRoot/h4-execution/harness/host.py" prepare --source "$archiveRoot/source" --manifest "$archiveRoot/manifest.json" --archive "$archiveRoot/source.zip" --catalogue $cataloguePath --bundle-dir $bundlePath --image-id $imageId --purpose harness-validation
# Independently review bundle.json, catalogue and all frozen script hashes here.
$reviewedBundleSha256 = 'ROOT_REVIEWED_BUNDLE_64_HEX_SHA256'
& C:/Python314/python.exe -I "$bundlePath/host.py" run --bundle $bundlePath --bundle-sha256 $reviewedBundleSha256 --run-dir $runPath --per-test-timeout 300 --pack-timeout 7200
```

For H4 packs only after successful validation/root release, change purpose to
`h4`; optional `--ids ID_A ID_B` makes a bounded explicit subset with all
unselected READY IDs recorded. Never infer completion from subset success.
The native command uses one container/install per disjoint task pack and fresh
OS pytest processes per baseline/mutant, not one shared pytest interpreter.

## Proposed bounded validation (not executed)

After source review, freeze a separate three-row validation catalogue against
the corrected source. Use one existing named, fast numerical oracle with a
previously demonstrated assertion-kill edit; retain that old result only as
selection rationale. On the same original target/function, add a genuinely
equivalent byte-changing edit (expected SURVIVED) and a valid-syntax explicit
ImportError (expected INFRA, zero credit). Do not add synthetic donated test
answers or weaken an existing oracle. Root reviews exact anchors and selectors
before execution; no listed H4 row receives credit for these validation runs.

Required observed outcome: same-source green named baselines; one genuine
primary call assertion candidate, one actual survivor, one actual import-error
zero-credit row; unchanged source manifest, full per-row byte/inventory restore
and fresh module origins. Check logs, JUnit and proof files independently. An
unexpected outcome blocks campaign release and is retained for repair. No full
suite, historical campaign, property profile or old gate is repeated for smoke.
