# SI9 Route B: USER RouterOS kit, run 9d92eeda

Status: RENDERED FOR ROOT REVIEW. NOT RUNNABLE YET. Nothing in this kit has been run, transported or given to the user.
Built image source `c4cfe1240b2c5b312c74fb33971c76d1290e5776` is distinct from control source `1d1d08a8f9aa0c4bda2a0d2bba749451450e63ea`; selected payload inputs remain unchanged. No same-HEAD fiction, rebuild, operator ACK or actual role acceptance.

- VERIFY is staged: U0 CLI capability first. Root ACKs the fully rendered STAGE1 manifest before initial tar/01 transport and U1. U1 supplies actual created-stopped/mount/file-ID facts; Root then reviews the FINAL render and its stage1 raw-SHA binding before only NEW final files are transferred. Original01/tar identities stay unchanged. No U2 role act before accepted PRE_U2_KIT and its original read-only capture. A file holding a placeholder cannot run.
- Claude has no RouterOS access. Every RouterOS line is the user's act; Root and Claude only judge transcripts and run the governed native cases on trader-test.

## Bindings

- Image: `trader-vps:0.2.1-si9b-c4cfe124`, tar sha256 `9d92eeda2cc27e9b8a71f4134b575132e5557640fb9b5f7058418ee1ba6ccd9c`, 168741376 bytes, R8 `9d92eeda` (IMAGE_BUILD_RECORD.json `e78fb4ca`, IMAGE_STATIC_CENSUS.json `56e6faf9`: 23 PASS, static only, no acceptance).
- Design: CLAUDE_SI9_ROUTE_B_DESIGN_V2.json `3c437230` (routeros_kit templates, token substitution and macro expansion only, plus the corrections named below).
- Root Q1-Q15: ROOT_ROUTE_B_Q1_Q15_DISPOSITION.json `948ffcbc`; Recon cleanup review RECON_ROUTE_B_CLEANUP_REVIEW.json `3d7f90db` with Root's HANDOFF answer 2026-11-09 22:32 UTC (B2-CLEAN1/2/3).
- Frozen route B source `1d1d08a8f9aa0c4bda2a0d2bba749451450e63ea` / immutable current source archive (renderer byte pins only; actual driver needs Root-owned detached Git source) (`tests/unit/deploy/test_si9_route_b_controls.py` `c788d88f`): the native-declared kit file names prepare and the judge accept, W_BOUND `KEY_MISSING`, import line `entries: 0`.
- Public KAT: tvk1 text of `tests/fixtures/vault/linux_vault_v1.json` (`e96062b0`, PUBLIC_SYNTHETIC_TEST_VECTORS_ONLY, Root Q8). It appears only in 01-setup.rsc (env value) and 09-rollback.rsc (the B2-CLEAN2 comparison); this text never quotes it.

## Rules for every step

1. TEST ONLY. Only the containers trader-si9b-ws, trader-si9b-wsx, trader-si9b-sbox and trader-si9b-probe, the veths veth-si9b-* on 172.31.8.0/24 (not bridged, no router-side address, no firewall change), the mount lists si9b-*, the env lists si9b-*, the RouterOS tar copy `nvme1/trader-vps-si9b-9d92eeda-arm64.tar` and the run directory `nvme1/test/data/si9b-9d92eeda`. Every container has restart-policy=no, start-on-boot=no, privileged=no.
2. Never touch trader-vps (its container, image, files or /data), the trader-test, trader-test2 and trader-test3 containers, br-vps, the firewall, the scheduler or the scripts. Only read-only prints look at them.
3. At most ONE trader-si9b container runs at any time (Q13). Every start file 02-08 refuses with SI9B_ONE_AT_A_TIME_REFUSED unless all four are stopped.
4. Imports: 01-setup.rsc and 09-rollback.rsc WITHOUT `verbose=yes` (they hold the public test env values and an echo would print them); every other .rsc WITH `verbose=yes`. No step prints an env value; U0 counts env rows only.
5. Type shell lines ONE AT A TIME and respect every GATE. Send the WHOLE terminal output of each step. Claude or Root saves it verbatim (UTF-8, LF) as `route-b/ros/U<n>.txt` and records its sha256 in `route-b/ros/INDEX.json` before judging (Q9).
6. Window (Q3, Q13, Recon condition 3): the HANDOFF line `TRADER-TEST .3 HELD BY ROUTE B` opens before the transport and stays open through O6; it is held again (or a fresh ownership/reference census is taken) for U9 and si9b-retire. Between the observe before a user act and the observe after it, no other native job of any uid runs on .3, and no .4/.5 native job runs during role runs or protected windows.
7. Failure rule: any unexpected word, state, identity, exit or `:error`: stop typing; only a role whose genuine original U1 CID/fields are fully captured may use its rendered S-*.rsc. Otherwise HOLD without guessed stop/remove effects. Send every transcript; Root runs the governed original observation; the RED or INFRA stays recorded and its cause is measured before any change or rerun. No retry, no budget change, no relaxed guard. Route B stays OPEN and keeps blocking full phases 5/6.
8. Rollback is conditional: rendered09 requires the genuine original U1 IDs/fields and Root-reviewed binding, not merely a same-shape current row. A partial01 failure before those facts exist is HOLD/cleanup debt, not universally runnable rollback. Preserve actual failure/full console/run/window and every actually recorded original ID; Root later gives a bounded disposition from ORIGINAL evidence. No invented OID/absence, fresh adoption or broad namespace delete. 10-files.rsc only after Root's written disposition (Q15). The data side (/data/si9b, /data/si9b-xfer) is removed only by Root's native si9b-retire.

## VERIFY placeholders (U0 capability and U1 actual created-stopped/mount rows)

| Name | Occurrences | What fills it |
|---|---|---|
| `V_STOPPED` | 02-probe.rsc x3, 03-ws-first.rsc x2, 04-ws-restart-ws3.rsc x4, 05-wsx-fresh-sbun.rsc x11, 06-sbox-neg.rsc x2, 07-sbox-pos.rsc x2, 08-sbox-restart.rsc x2, S-ws.rsc x1, S-wsx.rsc x1, S-sbox.rsc x1, S-probe.rsc x1, 09-rollback.rsc x1 | Boolean RouterOS expression that is true only for a STOPPED container, rendered against the variable named after the colon ($c, $s or $o), with its own parentheses. Actual U0 status getter is UNSUPPORTED on this router; actual U0 running=true and inactive stopped=nil are not a STOPPED observation. The positive stopped value MUST come from U1 newly created si9b rows after extraction. U2+ hashes must be rebound under an explicit Root protocol. P-ROS8. |
| `V_RUNNING` | 05-wsx-fresh-sbun.rsc x1 | Positive running-state expression for $s, from the actual U0 running trader-test row and inspected field. Not merely not-stopped: error/extracting states must refuse. |
| `V_HC_PROPS` | 01-setup.rsc x1 | The healthcheck properties on the probe's /container/add: healthcheck-cmd="/mnt/si9b-tool/hc.sh", interval 10s, timeout 5s, retries 3, start-period 0s, stop-on-unhealthy=no, in the exact 7.25 property names from U0 '/console/inspect request=syntax path=container,add'. Design token {V_HC_PROPS}; P-ROS2. |
| `V_HC_SHOW` | 02-probe.rsc x1 | Complete RouterOS :put statement printing SI9B-HCSHOW followed by $L and the measured probe health field. If no field exists the EXACT fallback is :put ("SI9B-HCSHOW " . $L . " NO_FIELD"). This leaves U26 healthcheck OPEN and is not a healthcheck success. No nonexistent getter is called. P-ROS8. |
| `V_SHELL` | U3-shell.txt x1, U6-shell.txt x1, U7-shell.txt x1, U8-shell.txt x1 | The exact 7.25 command that opens a shell in the container named after the colon, from U0 '/console/inspect request=syntax path=container,shell'. Design token {V_SHELL}; P-ROS2. |
| `CARRIER_CONTAINER_ID` | 10-files.rsc x2 | Quoted exact original trader-test RouterOS .id from U0, bound by Root to original root/image and accepted native prepared-root transition. |
| `CARRIER_ROOT` | 10-files.rsc x2 | Quoted exact original trader-test root-dir from U0; no current-row adoption. |
| `CARRIER_LISTS` | 10-files.rsc x2 | Quoted exact original trader-test mountlists from U0. |
| `CARRIER_IMAGE_GET` | 10-files.rsc x2 | Actual inspected original image-identity getter for $carrier; property metadata alone is not an unmeasured digest. Root must qualify U0 image identity or HOLD. |
| `CARRIER_IMAGE` | 10-files.rsc x2 | Quoted original U0 image identity value for the measured getter, bound to actual original carrier by Root. |
| `CARRIER_LIST` | 10-files.rsc x2 | Quoted exact original mount list carrying trader-test /data, from U0. |
| `CARRIER_MOUNT_ID` | 10-files.rsc x2 | Quoted exact original /data mount-row .id from U0. |
| `CARRIER_SRC` | 10-files.rsc x2 | Quoted exact original mount src value, one leading slash allowed only in the original recorded value; normalized path MUST equal nvme1/test/data. |
| `CARRIER_MODE` | 10-files.rsc x2 | Quoted exact original /data carrier mode from U0; any change refuses. |
| `RUN_DIR_ID` | 10-files.rsc x2 | Quoted actual original prepared run-dir RouterOS /file .id from U1, associated by Root with native original dev/ino/owner/mode and accepted PRE_U2_KIT/O6 continuity. No name-only ownership. |
| `OWN_CONTAINER_ID` | 02-probe.rsc x21, 03-ws-first.rsc x21, 04-ws-restart-ws3.rsc x30, 05-wsx-fresh-sbun.rsc x72, 06-sbox-neg.rsc x21, 07-sbox-pos.rsc x21, 08-sbox-restart.rsc x21, S-ws.rsc x8, S-wsx.rsc x8, S-sbox.rsc x8, S-probe.rsc x8, 09-rollback.rsc x28 | Quoted exact original U1-created role-container RouterOS .id from U1-identities.txt, bound to U1 raw SHA and finalKIT Root review; never recapture from a later row. |
| `OWN_MOUNT_ID` | 09-rollback.rsc x123 | Quoted exact original U1 mount-row .id for the literal list,dst pair; all41 captured without printing values. |
| `OWN_ENV_ID` | 09-rollback.rsc x15 | Quoted exact original U1 env-row .id for the literal list,key pair; values are never printed. |
| `OWN_VETH_ID` | 09-rollback.rsc x12 | Quoted exact original U1 veth-row .id for the literal name; no same-shape replacement adoption. |
| `OWN_ROOT` | 02-probe.rsc x7, 03-ws-first.rsc x7, 04-ws-restart-ws3.rsc x10, 05-wsx-fresh-sbun.rsc x24, 06-sbox-neg.rsc x7, 07-sbox-pos.rsc x7, 08-sbox-restart.rsc x7, S-ws.rsc x3, S-wsx.rsc x3, S-sbox.rsc x3, S-probe.rsc x3, 09-rollback.rsc x8 | Quoted exact original U1 root-dir for the literal role name; changed/unreadable value holds before effects. |
| `OWN_LAYER` | 02-probe.rsc x7, 03-ws-first.rsc x7, 04-ws-restart-ws3.rsc x10, 05-wsx-fresh-sbun.rsc x24, 06-sbox-neg.rsc x7, 07-sbox-pos.rsc x7, 08-sbox-restart.rsc x7, S-ws.rsc x3, S-wsx.rsc x3, S-sbox.rsc x3, S-probe.rsc x3, 09-rollback.rsc x8 | Quoted actual supported U1 layer-dir for the literal role name; unsupported/unreadable holds, no fallback. |
| `OWN_INTERFACE` | 02-probe.rsc x7, 03-ws-first.rsc x7, 04-ws-restart-ws3.rsc x10, 05-wsx-fresh-sbun.rsc x24, 06-sbox-neg.rsc x7, 07-sbox-pos.rsc x7, 08-sbox-restart.rsc x7, S-ws.rsc x3, S-wsx.rsc x3, S-sbox.rsc x3, S-probe.rsc x3, 09-rollback.rsc x8 | Quoted exact original U1 interface for the literal role name. |
| `OWN_IMAGE_GET` | 02-probe.rsc x7, 03-ws-first.rsc x7, 04-ws-restart-ws3.rsc x10, 05-wsx-fresh-sbun.rsc x24, 06-sbox-neg.rsc x7, 07-sbox-pos.rsc x7, 08-sbox-restart.rsc x7, S-ws.rsc x3, S-wsx.rsc x3, S-sbox.rsc x3, S-probe.rsc x3, 09-rollback.rsc x8, U1-identities.txt x4 | Actual genuine image-identity getter syntax for $issuedRole inspected before U1 capture, never guessed; missing support holds. |
| `OWN_IMAGE` | 02-probe.rsc x7, 03-ws-first.rsc x7, 04-ws-restart-ws3.rsc x10, 05-wsx-fresh-sbun.rsc x24, 06-sbox-neg.rsc x7, 07-sbox-pos.rsc x7, 08-sbox-restart.rsc x7, S-ws.rsc x3, S-wsx.rsc x3, S-sbox.rsc x3, S-probe.rsc x3, 09-rollback.rsc x8 | Quoted genuine original U1 image identity for the literal role, bound by Root to the actual imported image; no name-only image assumption. |
| `OWN_CONFIG_LAYER` | 02-probe.rsc x7, 03-ws-first.rsc x7, 04-ws-restart-ws3.rsc x10, 05-wsx-fresh-sbun.rsc x24, 06-sbox-neg.rsc x7, 07-sbox-pos.rsc x7, 08-sbox-restart.rsc x7, S-ws.rsc x3, S-wsx.rsc x3, S-sbox.rsc x3, S-probe.rsc x3, 09-rollback.rsc x8 | Quoted actual original config layer-dir under the recorded U1 Root window; changed or unsupported holds. |
| `OWN_CONFIG_TMP` | 02-probe.rsc x7, 03-ws-first.rsc x7, 04-ws-restart-ws3.rsc x10, 05-wsx-fresh-sbun.rsc x24, 06-sbox-neg.rsc x7, 07-sbox-pos.rsc x7, 08-sbox-restart.rsc x7, S-ws.rsc x3, S-wsx.rsc x3, S-sbox.rsc x3, S-probe.rsc x3, 09-rollback.rsc x8 | Quoted actual original config tmpdir under the recorded U1 Root window; changed or unsupported holds. |
| `OWN_INITIAL_ENVLIST` | 02-probe.rsc x2 | Quoted actual original U1 envlists value for the literal role; an unset probe value is measured, never invented. |
| `DIR_TYPE` | 01-setup.rsc x1, 10-files.rsc x1 | The quoted /file 'type' word RouterOS 7.25 reports for a directory (e.g. "directory"), from U0 '/file/print detail where (name="nvme1/test" or name="/nvme1/test")'. New for B2-CLEAN1; P-ROS11. |

## Preconditions measured at U0/U1 (any miss or HOLD: STOP)

- P-ROS1 trader-test's /data mount src is nvme1/test/data (with or without a leading '/'); nvme1/test/data/si9b, nvme1/test/data/si9b-xfer, nvme1/test/si9b-*, nvme1/trader-vps-si9b-* absent
- P-ROS2 7.25 syntax: container add has entrypoint, cmd, envlists, mountlists, root-dir, layer-dir, logging, start-on-boot, restart-policy (value no), privileged, memory-high, memory-max and the healthcheck-* names; container set accepts mountlists and envlists; mounts add has mode with rw and ro; the container shell form; file copy and file add forms
- P-ROS3 172.31.8.0/24 and the veth-si9b-* names unused
- P-ROS4 start-trader-vps and every scheduler start only named containers (never [find] all), so start-on-boot=no trader-si9b-* stay untouched
- P-ROS7 trader-test's print detail shows whether RouterOS adopts an image HEALTHCHECK for a container created without healthcheck-cmd; if it does, STOP and ask Root (the workshop health dispatcher prints the same role words, supervisor_image.py:3636-3662)
- P-ROS8: U0 authenticates the actual state-field syntax and the running value; U1 newly created si9b stopped rows supply the stopped value. If no health-output field exists, render the exact NO_FIELD fallback and keep U26 healthcheck OPEN, without calling a guessed getter or treating NO_FIELD as success.
- (v1 P-ROS5 moved to prepare's statvfs bound; v1 P-ROS6 log attribution is measured on the first U2 probe lines, one si9b container runs at a time and every run is bracketed by SI9B-MARK lines)
- P-ROS9 (new, B2-CLEAN1) the six read-only expression prints at the end of U0 answer exactly, in order: `num`, `nil`, `0`, `/nvme1`, `ab`, `0`. They measure the :find/:pick/:typeof/:tostr behaviour 10-files.rsc relies on.
- P-ROS10 (new, B2-CLEAN1) in the allowlisted identity getters and `/container/mounts/print detail` every container shows a non-empty root-dir and layer-dir and every mount row a src, and none equals, lies under or lies above `nvme1/test/data/si9b-9d92eeda` by whole components (one leading slash allowed). A miss is reported to Root before U1: 10-files.rsc would keep the run directory as cleanup debt.
- P-ROS11: U0 mount-add mode capability inspection must expose both rw and ro; otherwise STOP before U1. U1 prints all 41 stored list/src/dst/mode rows, each compared to 01 before U2 or cleanup. U0 /file supplies DIR_TYPE. No assumed mode words.
- P-ROS12: memory logging must route script/info and container output without prefix/regex loss to the inspected buffer; memory-lines >= 4096, memory-stop-on-full=no, and current log count recorded. Otherwise STOP. 4096 is a DESIGN floor; the prior review estimated roughly 750 lines for all 11 probes, NOT a measured maximum. Full mountinfo output has no proven static line maximum. Each probe now flushes immediately; absent/duplicate marker, missing END/count/result or truncation means UNKNOWN/STOP. No log setting is changed.
- P-ROS13: U0 records nvme1/test metadata plus its /file .id twice. U1 records original run-dir detail and .id after extraction. Immediately before 10 Root compares a fresh row/.id and all available creation metadata. Changed/missing/unqualified identity => retain directory as debt, do not run 10.
- P-ROS14: governed native prepare precreates every exact root/layer/mount source under the data-visible test paths, preserving original ID/mode records. 01 contains NO /file add/create and refuses absent prepared paths or the old outside-data root. Container extraction is NOT presumed mode-safe: post-U1/pre-role read-only observe must join original IDs and /data uid1000 mode0750. Drift/missing witness => HOLD and only Root governed restore; no role start.

## Steps

### U0: read-only prints (user)
- Use ONLY the listed allowlisted container getters. Broad container detail emits env-current values and is not part of this U0 successor. Actual U0 state flags and image getter are recorded in ACTUAL_U0_PROJECTION; do not replay completed reads. STOPPED still requires actual U1 roles; empty health status is not success. Log1000 below4096 remains HOLD; no logging setting is changed by this kit.

- Precondition: Root releases U0. Nothing else; U0 changes nothing.
- Type each line of `U0-read-only.txt` at the RouterOS prompt, in order:

  1. `/system/resource/print`
  2. `/disk/print detail`
  3. `/system/script/print detail where name=start-trader-vps`
  4. `/system/scheduler/print detail`
  5. `:foreach c in=[/container/find where name="trader-test"] do={:put ("id=" . [:tostr $c] . " name=" . [/container/get $c name] . " image-id=" . [/container/get $c image-id] . " root=" . [/container/get $c root-dir] . " layers=" . [/container/get $c layer-dir] . " mounts=" . [:tostr [/container/get $c mountlists]] . " interface=" . [/container/get $c interface] . " start-on-boot=" . [:tostr [/container/get $c start-on-boot]] . " privileged=" . [:tostr [/container/get $c privileged]] . " memory-max=" . [:tostr [/container/get $c memory-max]])}`
  6. `/container/mounts/print detail where dst="/data"`
  7. `:put [/container/config/get layer-dir]`
  8. `:put [/container/config/get tmpdir]`
  9. `/interface/veth/print detail`
  10. `/ip/address/print where address~"172.31.8."`
  11. `/ip/route/print where dst-address~"172.31.8."`
  12. `/container/print where name~"si9b"`
  13. `/container/mounts/print where list~"si9b"`
  14. `/container/envs/print count-only where list~"si9b"`
  15. `/file/print where name~"si9b"`
  16. `/console/inspect request=syntax path=container,add`
  17. `/console/inspect request=syntax path=container,set`
  18. `/console/inspect request=syntax path=container,mounts,add`
  19. `/console/inspect request=syntax path=container,shell`
  20. `/console/inspect request=syntax path=file,copy`
  21. `/console/inspect request=syntax path=file,add`
  22. `/system/logging/action/print detail where target=memory`
  23. `/system/logging/print`
  24. `:put [:len [/log/find]]`
  25. `/console/inspect request=completion input="/container/mounts/add mode="`
  26. `/console/inspect request=syntax path=container,stop`
  27. `/console/inspect request=syntax path=file,remove`
  28. `/console/inspect request=syntax path=container,envs,remove`
  29. `/console/inspect request=syntax path=container,mounts,get`
  30. `:foreach c in=[/container/find] do={:put ("id=" . [:tostr $c] . " name=" . [/container/get $c name] . " root=" . [/container/get $c root-dir] . " layers=" . [/container/get $c layer-dir] . " mounts=" . [:tostr [/container/get $c mountlists]])}`
  31. `/container/mounts/print detail`
  32. `/file/print detail where (name="nvme1/test" or name="/nvme1/test")`
  33. `:put [/file/find where (name="nvme1/test" or name="/nvme1/test")]`
  34. `:put [/file/find where (name="nvme1/test" or name="/nvme1/test")]`
  35. `:put [:typeof [:find "/a//b/" "//" -1]]`
  36. `:put [:typeof [:find "/a/b/" "//" -1]]`
  37. `:put [:find "//a/" "//" -1]`
  38. `:put [:pick "/nvme1/test/" 0 6]`
  39. `:put [:pick "ab" 0 9]`
  40. `:put [:len [:tostr [:nothing]]]`

- Paste back: the whole output, saved as `route-b/ros/U0.txt`.
- Then Claude/Root: check P-ROS1..P-ROS14 (any miss/HOLD: STOP). U0 cannot fill STOPPED. Initial U1-only and final U2+ hashes require explicit staged Root acceptance.
- Rollback: none needed.

### Transport and O0 (Claude/Root, not the user)

- After Root's initial STAGE1 ACK: P0 transport puts the immutable tar into /data/si9b-xfer and ONLY fully rendered01 into its kit directory. Governed prepare captures TRANSFER_STAGE1 and creates the exact source-pinned data/root directories. After U1, final transfer adds only the other13 RSC files: no recopy/rename of original01/tar. Root reviews the actual final read-only capture and issues accepted PRE_U2_KIT before the pre-U2 native observe; no silent hash/identity rebind. No md/txt/json/py is transported as a kit script. The exclusive window covers both stages.
- Root runs native si9b-prepare; its final gather is O0. Required: PREPARED, the tar sha256/size equal the build record, every kit sha256 equal KIT.json, all layout rows as designed. An unreadable or different tar is a STOP.

### U1: copy the image, then create (user)

- Precondition: O0 PREPARED and judged GREEN; window held.
- Lines:
  1. `/file/copy [find where (name="nvme1/test/data/si9b-xfer/trader-vps-si9b-arm64.tar" or name="/nvme1/test/data/si9b-xfer/trader-vps-si9b-arm64.tar")] name="nvme1/trader-vps-si9b-9d92eeda-arm64.tar"`
  2. `:put [/file/get [/file/find where (name="nvme1/trader-vps-si9b-9d92eeda-arm64.tar" or name="/nvme1/trader-vps-si9b-9d92eeda-arm64.tar")] size]` and repeat it until it prints exactly 168741376 (read only).
  3. `/import file-name=nvme1/test/data/si9b-xfer/kit/01-setup.rsc` (no verbose).
  4. `/container/print detail where name~"^trader-si9b-"` and repeat read-only until all four show stopped (image extracted).
  5. `/container/mounts/print detail where list~"^si9b-"`: save every stored mount row and compare all 41 tuples/modes to 01 before any U2 start.
  6. `/file/print detail where (name="nvme1/test/data/si9b-9d92eeda" or name="/nvme1/test/data/si9b-9d92eeda")` plus `:put [/file/find where (name="nvme1/test/data/si9b-9d92eeda" or name="/nvme1/test/data/si9b-9d92eeda")]`: preserve original run-dir row/identity for U9.
- STOP after U1: V_STOPPED comes only from these actual newly created stopped containers. Root must approve exact staged hash binding before U2; O0 hashes cannot silently change.
- Also execute the read-only U1-identities.txt block and archive all54 original object IDs in U1.txt. Final13 scripts bind those exact literals before mutable/start/stop/remove effects;09 preflights every original row before its first removal. A changed ID is not an absent original; no fresh adoption.
- Bind each original role CID to its actual U1 root-dir, supported layer-dir, interface and genuinely inspected image getter/value, plus original config layer-dir/tmpdir. Missing/unreadable/unsupported/changed fields HOLD before a set/start/stop/remove. Actual scripted mount/env changes must match the exact prior assignment before each set/start; stop helpers and rollback only quiesce/remove exact original identities and do not grant arbitrary mount/env changes.
- The original role identity and fields are rechecked immediately before EACH role effect, including every09 container removal. If one legitimate removal has already occurred, a later changed original remains present with the remaining cleanup debt; the valid prefix is preserved rather than represented as no effects.
- Expect: `SI9B_CREATED_NOT_STARTED run 9d92eeda: ...`; no `:error`.
- Paste back: the whole output as `route-b/ros/U1.txt`.
- Refusals: SI9B_NAME_COLLISION, SI9B_IFACE_COLLISION, SI9B_SUBNET_COLLISION, SI9B_MOUNT_COLLISION, SI9B_ENV_COLLISION, SI9B_RUN_DIR_EXISTS_PRESERVE_IT, SI9B_FRESH_EXISTS_PRESERVE_IT, SI9B_COPY_EXACT_IMAGE_FIRST, SI9B_IMAGE_SIZE_REFUSED: nothing after the error ran; save the transcript; failure rule.
- If RouterOS refuses the tar: STOP; the to_docker_archive fallback (image procedure 8) is Root's decision.
- Rollback:09 without verbose only after genuine original U1 identity binding exists. Partial01 before that is HOLD/debt: preserve original failure/evidence and await bounded Root disposition, never fabricate missing IDs.

### U2: probe every mount list (user, about 25-35 min)

- Precondition: U1 judged; all four stopped.
- The source-pinned probe parent waits for its ONE actual child containing the entire original probe body including sleep60, prints SI9B-PROBE-RESULT child <actual wait status> and exits with it. Require exactly one child result0 plus complete original census. This is CHILD_WAIT_RESULT, NOT whole-container exit0; whole-container exit remains UNMEASURED. Await natural completion in the existing wait budget; a premature S-probe stop consumes the attempt as HOLD.
- Lines: `/import file-name=nvme1/test/data/si9b-xfer/kit/02-probe.rsc verbose=yes`. Each probe immediately prints its complete marker-relative window after natural stopped state and actual source-owned CHILD_WAIT_RESULT. This is not a whole-container exit check. Do NOT append duplicate LOGPRINT for U2.
- Expect: 11 `SI9B-HCSHOW <list> ...` lines, `SI9B_U2_DONE: ...`; the log shows for each of the 11 lists a `SI9B-MARK 9d92eeda U2 <list>` line followed by SI9B-PROBE-BEGIN ... SI9B-PROBE-END.
- Paste back: the whole output as `route-b/ros/U2.txt`. Claude/Root run the U2 table judge (U2_TABLES.json); it must be GREEN before any role container starts (design step 13).
- Rollback: 09-rollback.rsc.

### U3: first workshop start and census (user)

- Precondition: U2_TABLES GREEN; all four stopped; window held.
- Lines: `/import file-name=nvme1/test/data/si9b-xfer/kit/03-ws-first.rsc verbose=yes`, then the lines of `U3-shell.txt`:

  1. (RouterOS prompt, opens the container shell) `<<VERIFY:V_SHELL:trader-si9b-ws>>`
  2. (container shell) `sh /mnt/si9b-tool/census.sh`
  3. (container shell, leaves it) `exit`
  4. (RouterOS prompt) `/import file-name=nvme1/test/data/si9b-xfer/kit/S-ws.rsc verbose=yes`
  5. (RouterOS prompt) `/log/print where message~"SI9B-|WORKSHOP_|SBOX_|SELFTEST_|CONSENT_|IMAGE |trader-si9b-"`

- Expect in the log, per marker window (`SI9B-MARK 9d92eeda <tag>` up to the next marker), exactly these role words:
  - `U3 ws-first`: WORKSHOP_BENCH_EXPORTED
- Paste back: the whole output as `route-b/ros/U3.txt`. Then Root: native si9b-observe O1; its transition judge must be GREEN before the next user act.
- Rollback: stop a running container with its S-*.rsc, then 09-rollback.rsc once the evidence is saved.

### U4: workshop restart and ws3 (user)

- Precondition: O1 judged GREEN; all four stopped.
- Lines: `/import file-name=nvme1/test/data/si9b-xfer/kit/04-ws-restart-ws3.rsc verbose=yes`, then `/log/print where message~"SI9B-|WORKSHOP_|SBOX_|SELFTEST_|CONSENT_|IMAGE |trader-si9b-"`.
- Expect in the log, per marker window (`SI9B-MARK 9d92eeda <tag>` up to the next marker), exactly these role words:
  - `U4 ws-restart`: WORKSHOP_BENCH_EXPORTED
  - `U4 ws3`: WORKSHOP_BENCH_FROZEN_KEY_MISSING
- Paste back: the whole output as `route-b/ros/U4.txt`. Then Root: native si9b-observe O2; its transition judge must be GREEN before the next user act.
- Rollback: stop a running container with its S-*.rsc, then 09-rollback.rsc once the evidence is saved.

### U5: wsx baseline, placeholder, v2a-v2d, fresh, unmounted sbox (user)

- Precondition: O2 judged GREEN; all four stopped.
- Lines: `/import file-name=nvme1/test/data/si9b-xfer/kit/05-wsx-fresh-sbun.rsc verbose=yes`, then `/log/print where message~"SI9B-|WORKSHOP_|SBOX_|SELFTEST_|CONSENT_|IMAGE |trader-si9b-"`.
- Expect in the log, per marker window (`SI9B-MARK 9d92eeda <tag>` up to the next marker), exactly these role words:
  - `U5 wsx-baseline`: WORKSHOP_BENCH_EXPORTED
  - `U5 wsx-placeholder`: WORKSHOP_VAULT_KEY_REFUSED
  - `U5 v2a`: WORKSHOP_UNRESTORED_MOUNT
  - `U5 v2b`: WORKSHOP_UNRESTORED_MOUNT
  - `U5 v2c`: WORKSHOP_UNRESTORED_MOUNT
  - `U5 v2d`: WORKSHOP_UNRESTORED_MOUNT
  - `U5 fresh`: WORKSHOP_BENCH_HELD_EXPORT_TRANSPORT_REFUSED
  - `U5 sbun`: SBOX_UNRESTORED_MOUNT
- Paste back: the whole output as `route-b/ros/U5.txt`. Then Root: native si9b-observe O3; its transition judge must be GREEN before the next user act.
- Rollback: stop a running container with its S-*.rsc, then 09-rollback.rsc once the evidence is saved.

### U6: sbox on si9b-sbrw (negative init) (user)

- Precondition: O3 judged GREEN; all four stopped.
- Lines: `/import file-name=nvme1/test/data/si9b-xfer/kit/06-sbox-neg.rsc verbose=yes`, then the lines of `U6-shell.txt`:

  1. (RouterOS prompt, opens the container shell) `<<VERIFY:V_SHELL:trader-si9b-sbox>>`
  2. (container shell) `sh /mnt/si9b-tool/census.sh`
  3. (container shell) `sh /mnt/si9b-tool/ready.sh UNRESTORED; echo "SI9B-EXIT ready $?"`
     - GATE: continue ONLY after SI9B-EXIT ready 0. If not, type `exit` now, skip to the stop line and follow the failure rule.
  4. (container shell) `if [ -e /tmp/si9b-u6-init.stdout ] || [ -L /tmp/si9b-u6-init.stdout ] || [ -e /tmp/si9b-u6-init.stderr ] || [ -L /tmp/si9b-u6-init.stderr ]; then printf "SI9B-U6-CAPTURE-EXISTS STOP\n"; else (set -C; /usr/local/sbin/trader-safebox init >/tmp/si9b-u6-init.stdout 2>/tmp/si9b-u6-init.stderr); rc=$?; printf "SI9B-U6-STDOUT-BEGIN\n"; cat /tmp/si9b-u6-init.stdout; printf "SI9B-U6-STDOUT-END\nSI9B-U6-STDERR-BEGIN\n"; cat /tmp/si9b-u6-init.stderr; printf "SI9B-U6-STDERR-END\nSI9B-EXIT init %s\n" "$rc"; fi`
  5. (container shell, leaves it) `exit`
  6. (RouterOS prompt) `/import file-name=nvme1/test/data/si9b-xfer/kit/S-sbox.rsc verbose=yes`
  7. (RouterOS prompt) `/log/print where message~"SI9B-|WORKSHOP_|SBOX_|SELFTEST_|CONSENT_|IMAGE |trader-si9b-"`

- Expect in the shell, in this order (full lines): `SI9B-READY UNRESTORED <n>`; `SI9B-EXIT ready 0`; `SBOX_INIT_PINS_HELD_BENCH_TRANSPORT_REFUSED`; `IMAGE operation refused`; `SI9B-EXIT init 78`.
- Paste back: the whole output as `route-b/ros/U6.txt`. Then Root: native si9b-observe O4; its transition judge must be GREEN before the next user act.
- Rollback: stop a running container with its S-*.rsc, then 09-rollback.rsc once the evidence is saved.

### U7: sbox on si9b-sb (import and init) (user)

- Precondition: O4 judged GREEN; all four stopped.
- Lines: `/import file-name=nvme1/test/data/si9b-xfer/kit/07-sbox-pos.rsc verbose=yes`, then the lines of `U7-shell.txt`:

  1. (RouterOS prompt, opens the container shell) `<<VERIFY:V_SHELL:trader-si9b-sbox>>`
  2. (container shell) `sh /mnt/si9b-tool/census.sh`
  3. (container shell) `sh /mnt/si9b-tool/ready.sh UNRESTORED; echo "SI9B-EXIT ready $?"`
     - GATE: continue ONLY after SI9B-EXIT ready 0. If not, type `exit` now, skip to the stop line and follow the failure rule.
  4. (container shell) `/usr/local/sbin/trader-vault import-legacy /mnt/oldvault; echo "SI9B-EXIT import $?"`
     - GATE: continue ONLY after the line entries: 0 and SI9B-EXIT import 0. If not, type `exit` now, skip to the stop line and follow the failure rule.
  5. (container shell) `/usr/local/sbin/trader-safebox init; echo "SI9B-EXIT init $?"`
     - GATE: continue ONLY after BOUND and SI9B-EXIT init 0. If not, type `exit` now, skip to the stop line and follow the failure rule.
  6. (container shell) `/usr/local/sbin/trader-safebox init; echo "SI9B-EXIT init2 $?"`
  7. (container shell, leaves it) `exit`
  8. (RouterOS prompt) `/import file-name=nvme1/test/data/si9b-xfer/kit/S-sbox.rsc verbose=yes`
  9. (RouterOS prompt) `/log/print where message~"SI9B-|WORKSHOP_|SBOX_|SELFTEST_|CONSENT_|IMAGE |trader-si9b-"`

- Expect in the shell, in this order (full lines): `SI9B-READY UNRESTORED <n>`; `SI9B-EXIT ready 0`; `entries: 0`; `SI9B-EXIT import 0`; `BOUND`; `SI9B-EXIT init 0`; `FINALIZED`; `SI9B-EXIT init2 78`.
- Paste back: the whole output as `route-b/ros/U7.txt`. Then Root: native si9b-observe O5; its transition judge must be GREEN before the next user act.
- Rollback: stop a running container with its S-*.rsc, then 09-rollback.rsc once the evidence is saved.

### U8: sbox restart on si9b-sb (user)

- Precondition: O5 judged GREEN; all four stopped.
- Lines: `/import file-name=nvme1/test/data/si9b-xfer/kit/08-sbox-restart.rsc verbose=yes`, then the lines of `U8-shell.txt`:

  1. (RouterOS prompt, opens the container shell) `<<VERIFY:V_SHELL:trader-si9b-sbox>>`
  2. (container shell) `sh /mnt/si9b-tool/census.sh`
  3. (container shell) `sh /mnt/si9b-tool/ready.sh KEY_MISSING; echo "SI9B-EXIT ready $?"`
  4. (container shell, leaves it) `exit`
  5. (RouterOS prompt) `/log/print where message~"SI9B-|WORKSHOP_|SBOX_|SELFTEST_|CONSENT_|IMAGE |trader-si9b-"`
  6. (RouterOS prompt) `/import file-name=nvme1/test/data/si9b-xfer/kit/S-sbox.rsc verbose=yes`

- Expect in the shell, in this order (full lines): `SI9B-READY KEY_MISSING <n>`; `SI9B-EXIT ready 0`.
- Paste back: the whole output as `route-b/ros/U8.txt`. Then Root: native si9b-observe O6 (then the main window closes); its transition judge must be GREEN before the next user act.
- Rollback: stop a running container with its S-*.rsc, then 09-rollback.rsc once the evidence is saved.

### U9: remove the kit's own RouterOS config, then its RouterOS files (user)

- Precondition: Root's native acceptance disposition of ROUTE_B_RESULT (ROOT_ROUTE_B_NATIVE_ACCEPTANCE.json), or a written Root failure disposition that names U9 (Q15); all four trader-si9b stopped; the .3 window held again or a fresh ownership/reference census taken (Recon condition 3); U1.txt shows `SI9B_CREATED_NOT_STARTED run 9d92eeda` and its actual file-ID row is bound by Root to the original native-prepared DATA root identities and accepted transitions. 01 requires that prepared new root and refuses the old outside-DATA root; no RouterOS directory creation is inferred.
- Lines:
  1. `/import file-name=nvme1/test/data/si9b-xfer/kit/09-rollback.rsc` (no verbose). Expect `SI9B_OWN_CONFIG_REMOVED run 9d92eeda`.
- Before 10: read-only /file detail and find of nvme1/test/data/si9b-9d92eeda; Root compares the ORIGINAL U1 row/.id and all available creation metadata. Missing/changed/unqualified identity => KEEP as debt, no 10.
  2. Only after line 1 printed that: `/import file-name=nvme1/test/data/si9b-xfer/kit/10-files.rsc verbose=yes`. Expect `SI9B_TAR_ABSENT run 9d92eeda`, two `SI9B-RUNDIR-CENSUS pass 1|2 ... refs 0 foreign 0 entries ...` lines and `SI9B_FILES_REMOVED run 9d92eeda: ...`.
- Refusals of 09 (the object stays exactly as it is): SI9B_NOT_UNIQUE, SI9B_FOREIGN_ROOT, SI9B_NOT_STOPPED, SI9B_WAIT_FOR_OWN_CONTAINER_REMOVAL_THEN_REPEAT, SI9B_MOUNT_STILL_REFERENCED, SI9B_IFACE_NOT_UNIQUE, SI9B_FOREIGN_INTERFACE, SI9B_MOUNT_NOT_UNIQUE, SI9B_FOREIGN_MOUNT, SI9B_FOREIGN_MOUNT_MODE (B2-CLEAN3), SI9B_UNEXPECTED_MOUNT_LEFT_PRESERVED, SI9B_ENV_NOT_UNIQUE, SI9B_FOREIGN_ENV (B2-CLEAN2), SI9B_UNEXPECTED_ENV_LEFT_PRESERVED. 09 is idempotent: rows it already removed are skipped on a repeat.
- Refusals of 10 (B2-CLEAN1; everything named stays, recorded as explicit cleanup debt): SI9B_CONTAINERS_STILL_PRESENT, SI9B_TAR_NOT_UNIQUE, SI9B_FOREIGN_TAR, SI9B_TAR_STILL_PRESENT_HELD, SI9B_RUN_DIR_NOT_UNIQUE_HELD, SI9B_RUN_DIR_NOT_DIRECTORY_HELD, SI9B_RUN_DIR_REFERENCED_HELD (with the SI9B-RUNDIR-REF lines naming each reference), SI9B_RUN_DIR_FOREIGN_ENTRY_HELD (with SI9B-RUNDIR-FOREIGN lines), SI9B_RUN_DIR_CHANGED_HELD, SI9B_RUN_DIR_STILL_PRESENT_HELD. No forced, regex or repeated removal follows a refusal.
- Paste back: the whole output as `route-b/ros/U9.txt`. Then Root: native si9b-retire (data side).

U6 capture files /tmp/si9b-u6-init.stdout and .stderr are fixed no-clobber test rootfs artifacts. Stdout must be empty; stderr exactly two original lines with LF, one marker pair and status78. They remain explicit ephemeral rootfs debt until original container/run-dir retirement; no arbitrary file cleanup follows failure.
## LOGPRINT

`/log/print where message~"SI9B-|WORKSHOP_|SBOX_|SELFTEST_|CONSENT_|IMAGE |trader-si9b-"` (role words, tool lines and run markers only; no other container's lines).

## The three cleanup corrections (Recon B2-CLEAN1/2/3, Root 22:32)
- Exact test-executor carrier cofactor: only the original U0 trader-test container identity/root/image/mountlists and its one original mount-row ID/list/src/dst/mode may carry the strict-descendant prepared run tree. All fields are rechecked before any 10 effect and in BOTH complete censuses. The carrier is never modified/removed; every other ancestor or in-target reference still holds. Root must bind U0/U1 raw identity to original native prepared dev/ino/owner/mode and accepted transitions before filling these literals; missing proof => no 10.

- B2-CLEAN3 (09-rollback.rsc): each of the 41 mount blocks keeps the design's list+dst find, uniqueness test and src test (either slash form) and adds `[/container/mounts/get $m mode] != "rw|ro"` with the mode 01-setup.rsc created; a flip is retained and refused with SI9B_FOREIGN_MOUNT_MODE <list> <dst>.
- B2-CLEAN2 (09-rollback.rsc): the packed five-row loop is replaced by five explicit blocks, each selecting list+key, refusing a duplicate and comparing `[/container/envs/get $e value]` with the created value before the remove; a changed or missing value is retained and refused with SI9B_FOREIGN_ENV <list> <key>; no line prints a value and the file is imported without verbose.
- B2-CLEAN1 (10-files.rsc): the tar copy is removed only at its exact name and size. The run directory is removed only after two complete census passes over EVERY container's root-dir and layer-dir and EVERY mount row's src: a path that equals, lies under or lies above the run directory by whole components (after removing at most one leading slash) is a reference, and an empty or non-canonical path (double slash, `.` or `..` component, trailing slash) counts as one; the entry must be one directory (DIR_TYPE), its direct entries only ws, wsx, sbox, probe and layers, and the same entry with the same entries in both passes; the removal happens inside pass 2 right after its recheck. Anything else keeps the directory with a *_HELD word. RouterOS creation identity is not assumed: actual U0/U1 metadata and .id continuity must be qualified; the owned identity requires the actual original native prepared dev/ino/owner/mode, the U1 RouterOS file-ID association, Root-accepted transition continuity and the unchanged exact entry/child set in both censuses. 01 requires the native-precreated new DATA root and refuses only the old outside-DATA root. Missing identity proof keeps the directory as debt.

## Controls

`kit_controls.py` (run `C:/Python314/python.exe -I kit_controls.py` in this folder) runs the rendered 09-rollback.rsc and 10-files.rsc through a closed RouterOS-subset interpreter over RouterOS-print-shaped DATA built from 01-setup.rsc's own add lines plus synthetic trader-vps/trader-test/2/3 rows, and checks the actual error word, put lines and removals; mutants of each subject (the design-v2 text and single-guard deletions) must turn the controls RED. It measures nothing on RouterOS.
