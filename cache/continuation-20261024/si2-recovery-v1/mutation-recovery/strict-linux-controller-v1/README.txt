SI2 strict Linux controller, preparation only

Scope: these four helper files and evidence only. No native campaign has run. The original payload remains unchanged in ../payload.json. No product source or authoritative gate code is modified.

Static invocation (new report path each time):
C:/Python314/python.exe -I -X utf8 controller.py preflight <canonical-cache-archive> --report <this-directory>/preflight-current-source.json

Future invocation after ROOT source integration, actual strict GREEN full gate, and independent controller review:
C:/Python314/python.exe -I -X utf8 controller.py execute <canonical-cache-archive> --release <canonical-cache>/release.json --label SI2-STRICT-MUTATIONS-<unique-label>

Release JSON must contain status=RELEASED_AFTER_INDEPENDENT_REVIEW, source_head, source_manifest_sha256, source_zip_sha256, payload_sha256, and the exact four-file bundle map from preflight. It must name independent_review and authoritative_gate_binding receipts as {path,sha256}.

Independent controller review receipt: status=CLOSED, findings_count=0, bundle=<exact four-file map>.
Authoritative gate binding receipt: status=QUALIFIED_AUTHORITATIVE_GATE_GREEN, source_before_after_exact=true, source_head, source_manifest_sha256, and summary={path,sha256} identifying the actual authoritative full-gate summary. The summary must itself be strict GREEN with tools and both complete pytest legs. The frozen gate may report unknown head; only the explicit source-identity binding receipt supplies that archive identity. ROOT must establish the binding from actual saved source proofs, not synthesize passing evidence.

The native campaign uses the pinned existing image ID (never builds or downloads), official ContainerSpec/run_container and offline snapshot/install. It mounts the immutable source and control inputs read-only, with a separate disposable ext4 scratch and a writable evidence directory. It performs baseline union57; 44 one-at-a-time mutants in each of two rounds; restoration of every source byte after each trial; and union57 green after each round. All pytest children are fresh and use the official recorder plus an observation-only plugin. Unique bytecode-cache paths and -B avoid stale mutant code.

A kill requires an exact named test call AssertionError or pytest.raises DID NOT RAISE. Collection/setup/teardown errors, arbitrary call exceptions, skips, xfail, deselection, unrelated or missing IDs, missing reports, timeouts and identity drift invalidate the campaign. A mutant failure is retained before stopping; it is not retried or relabelled. Restoration always runs in finally. Logs and both recorders are retained under runs/<label>.

Limits: original six target byte pins only; static selector validation cannot validate parameter IDs. The first baseline does that. Historical source preflight is tool preparation only and grants no acceptance. Source integration, current gate, independent review, mutation execution, verified merge and full SI2/P6 acceptance remain open. No router, provider, credentials, release or LIVE authority.

Review repair R1: runtime tag and immutable image ID must match the qualifying full-gate summary. Exact Python patch and Linux x86_64 must agree across all three gate containers, the official campaign report and the native campaign report. source.zip hash and every ZIP member/content are checked against the frozen manifest at host preflight before and after; the native controller also checks ZIP hash before and after. Original pre-R1 helper bytes/review/proof remain in before-r1/.
