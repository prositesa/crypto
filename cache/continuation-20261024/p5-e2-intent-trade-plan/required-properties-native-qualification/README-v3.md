# E2 required property evidence qualification V3 (offline, no rerun)

The preserved official native run on source d91221130434f7ce676316f9c7da74e4b068b59a completed with4PASS, exit0 and no failure/error/skip/deselection. Each selected property reports10000 valid passing examples and explicit0failing. Invalid counts748/0/694/0 are retained separately and do not contribute to valid counts. This closes only the required four10k evidence obligation, not E2 or Phase5.

The original V2 result remains byte-exact with `required_valid_10000_each_proven=false`. Its parser searched for "passing examples" / "failing examples"; the pinned native version writes "10000 passing, 0 failing, and N invalid test cases". V3 qualifies those actual four unique node blocks, one explicit triple and10000-example stop per block, the authoritative native report and the immutable source identity. It never modifies or overwrites the old result/raw/helper.

All1335 source hashes and all1335 ZIP member hashes were independently checked; ZIP37089dfd, gate447923da, conftesta7b7a5db and raw4d7a6b68 are pinned. The official single-run summary has no image field and its inner head is unknown in the gitless archive; the external manifest/ZIP and source bytes establish d912 identity. Historical daemon events4db8c90e bind the actual container f6a5c79d44bd to the frozen source mount, official tag trader-linux-test:c4c2f8cdce5c, inherited keyc4c2f8cdce5c, and die exit0. Source-pinned base, Dockerfile and lock inputs independently reproduce that image key.

Evidence limit: the full historical runtime image ID is absent from the events/single summary. Current-image inspect is not proof of past execution, so no full image SHA is claimed. The later authoritative E2 gate will record fullID.

The120s text is a faulthandler stack diagnostic (`pyproject.toml` setting120); the official gate's separate job timeout is7200s. Pytest then finished197.19s with4PASS, and the actual container died0 after215s. No deadline, profile, source or settings changed. This diagnostic is not classified as a job timeout.

`qualify_required_properties_v3.py` contains no subprocess/Docker/test invocation. Nine synthetic stdlib fixtures test the current format and reject missing failing count,9999 valid,2 failing, partial nodes, duplicate node/count rows and missing stop. `qualified-result-v3.json` is derived offline from the original run. ROOT reviews V3 before consuming it and running the separate dev timing helper67e03 once; do not rerun40k.
