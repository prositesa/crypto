# Measured CLI disposition repairs — CLOCK_ONLY primary delta

Actual R1 B on bf5 ended3 FAIL/2702 PASS/1 existing native-only skip;
pytest718.3s, retained archive845d7f99bebf473a228a943bcd9c1bd553625cb6daf89a74df560fdf8114d9ea.
Two failures require the official outer `/usr/local/bin/python3.14`; the third
architecture failure identifies two direct `datetime.now` calls outside the central
Clock. No exception/noqa can waive that rule. No runtime is run by this packet.

P6 has already adopted the interpreter fix in actual
`f2402b80f09f614f7b59023e8e8e858cf2ea6e44` (helperSHA9d66cd9080058bdaad971532f7891b4c36a3938662c49f04125f1b3045bd89c1).
Therefore adopt `CLOCK_ONLY.full-index.patch` over that actual source, contextually
on newer source if needed; never reapply the outer interpreter hunk. The combined
bf5 patch is a reference proving containment of superseded one-line7b1c31e6 only.
The prior packet and RED receipts remain unchanged.

The helper obtains the original real `trader_domain.clock.Clock` lazily through
`gate.source_clock(gate.ROOT)` only after every existing validation, Root ACK,
target and transport-size check. It records `clock.now_utc().isoformat()` immediately
before the actual remote call and in its existing finally immediately afterward.
The central implementation owns the host read and returns aware UTC. No timestamp
is removed, restamped, faked or moved into opaque native code. All native code,
deadlines, ownership/census/order/ACK/CLEAN guards and historical literals are held.

The only gate change extracts its existing SystemClock constructor into the typed
lazy `source_clock(source)->Clock`. Existing container `_Stopwatch` calls that same
constructor and retains every other statement/method. The source documents the
additional closed development-metadata use. Ordinary gate operations remain
stdlib-only on the laptop. The one incident census/retire invocation must instead
use the existing repository `.venv/Scripts/python.exe`, which has the already
installed Pydantic dependency required by central clock. Plain C:/Python314 does
not have it. No dependency is installed and no environment is mutated.

Future source-qualified/reviewed operation template (not executed here):

```text
C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/run_with_receipt.py QUALIFIED_DETACHED_SOURCE UNIQUE_LABEL --diagnostic router-cli-incident-retire --phase census --evidence NEW_OWNED_EVIDENCE_PATH
```

Only after that exact fresh census is inspected and Root writes the original
same-source bound ACK may the corresponding phase-retire invocation occur, with
`--root-ack ACK_PATH` and the same `.venv` interpreter. The unchanged receipt tool
launches its child with `sys.executable`, preserving the concrete host dependency.
This is development-tool metadata, never Windows trading runtime/product tests.

AST/Ruff/format and strict Mypy only are performed on Windows. All47 existing
controller controls and both outer-entry causal assertions are byte-held. The
bf5 and actual f240 Python projections with the candidate are identical: their
only differences are two docs and the one already-absorbed interpreter line.
Native literal/value bytes and every other helper function/guard are statically
compared; the main's only behavioral delta is clock composition/read calls.

Before any SSH, P6 must extend its path lease for the actual clock cause, adopt the
two-path delta and extend the same privileged review to the combined actual source.
Root must bind its finite pregate consumer policy to the exact reviewed new helper
SHA in MANIFEST.json, retaining both original historical Git blobs and all stale
current guards. That tool change needs actual review. Then run unchanged official
affected B/requiredA with all importers, preserve all previous RED archives, and
only actual GREEN permits the original read-only census→Root inspection/ACK→same
qualified retire. This proposal grants no native/census/ACK/cleanup/phase acceptance.
