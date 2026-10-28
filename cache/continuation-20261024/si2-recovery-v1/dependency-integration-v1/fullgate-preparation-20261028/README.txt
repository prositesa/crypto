SI2 complete A/B legs adapter: PREPARED ONLY, HOLD DOCKER

Canonical helper: run_required_legs.py. Current source 963285a5e/1530/ZIP418d6643, immutable official gate d669f860. Reuses the actual current tools container result, raw fd72d92f, parsed JSON 2dd9723a, qualified receipt 38c6d8c4. It never reruns tools. The full original A and B suites receive no selectors, using unchanged official leg_spec, PYTEST_TIMEOUT_S, governed run_container through _run_parallel, observe and compare.

Current helper and static proof are in readiness-v2.json / preflight-v2.json. The first draft (27d0e708) and incorrect synthetic deselection expectation remain preserved in before-complete-leg-shape-v1/ and preparation-first-failure.json; pattern-and-source.json describes that historical draft. Official compare does not reject deselection, so the adapter separately qualifies complete-leg shape, zero deselection, native runtime/snapshot and process/step exit consistency. The official judge source is unchanged.

Static preparation only (use a fresh report path):
C:/Python314/python.exe -I -X utf8 run_required_legs.py prepare --report <this-folder>/preflight-<new-id>.json

Future native invocation, ONLY after independent helper review AND a separate ROOT idle-window release following ROOT P5 profiling:
C:/Python314/python.exe -I -X utf8 run_required_legs.py execute --release <this-folder>/ROOT-native-release.json

Release fields: schema=si2-full-legs-release-v1; native_execution_authorized=true; ROOT_idle_window_released=true; adapter_sha256; source_head; source_manifest_sha256; source_zip_sha256; independent_review={path,sha256}. Review receipt fields: status=CLOSED; findings_count=0; adapter_sha256=<exact current helper>. Fields and bytes must match preparation. No default execution exists; missing review or idle release stops before Docker.

Execution checks the already installed pinned image, never builds or downloads. It preserves actual raw/parsed tools and native A/B results, and emits an official-compatible summary with strict policy, source head, image, locks, all three actual container metadata records, counts and findings. Native tools step exits are copied unchanged from the actual result marker; no success exits are invented. Full source inventory/hash, ZIP, manifest, helper, tools, source review, execution release and image are checked before and after. An identity mismatch makes the result unqualified/nonzero even when pytest passes.

This helper performs no mutation campaign, merge, product edit, memory edit, router action or phase closure. Fullgate source acceptance, strict44x2, integrated review/verifiedmerge and fullSI2/P6/release remain open. Do not execute while ROOT P5 profile needs its idle window.
