# Lane D verification 2026-10-23: P17 and LX plans

Plans: C:/Users/NSDAA/CRYPTO/.cache/p17-design/PLAN.md and C:/Users/NSDAA/CRYPTO/.cache/linux-design/PLAN.md.
Method: every line containing UNVERIFIED (grep, including the appended amendments) plus the items listed in P17 section 10; official sources only, accessed 2026-10-23; no login, no account, router or exchange action.
Counts: CONTRADICTED 1, NOT WEB-VERIFIABLE 29, STILL UNVERIFIED 2, VERIFIED 23 (total 55).
Backups of the original plan bytes (before the lane D appendix): backup/p17-design-PLAN.md and backup/linux-design-PLAN.md.
Review corrections 2026-10-23 (reviewer findings in ../review-findings.json, group p17-linux; each re-checked on official sources): REAL P17-01 (residual key-creation check added; verdict stays CONTRADICTED), P17-02 (label now "VERIFIED (none documented)"), P17-16 (verdict split: Gemini CLI VERIFIED, agy STILL UNVERIFIED), LX-16 (quote replaced by a contiguous line); REJECTED P17-08 (no correction needed). The counts above are by primary label and do not change. Pre-review bytes of the edited files: pre-review/. Plan bytes before the review subsection: backup-r2/. Each plan now ends with the subsection "VERIFICATION 2026-10-23 (lane D) — review corrections".

| ID | Fact | Plan line(s) | Verdict | File |
|---|---|---|---|---|
| P17-01 | Binance 90-day expiry of trading keys without an IP allow-list | .cache/p17-design/PLAN.md :817, :1189, :1828, :1853 (first half) | CONTRADICTED (the 90-day rule; residual check NOT WEB-VERIFIABLE: the key's futures-trading permission and absence of a validity date, his API Management page at FN16 key creation) | P17-01-binance-key-90day-expiry.md |
| P17-02 | A documented expiry field in apiRestrictions | .cache/p17-design/PLAN.md :1293, :1189 (second sentence), :1853 (second half) | VERIFIED (none documented) | P17-02-apirestrictions-expiry-field.md |
| P17-03 | The __Host- cookie prefix on an IP host (iOS Safari) | .cache/p17-design/PLAN.md :886, :1882 | NOT WEB-VERIFIABLE (needs his iPhone pairing test at FN35) | P17-03-host-cookie-prefix-ip-host.md |
| P17-04 | "The P5 UNVERIFIED exchange facts" on the pre-live page | .cache/p17-design/PLAN.md :969 | STILL UNVERIFIED (outside lane D; settled by the lane that verifies p5-design/PLAN.md) | P17-04-p5-unverified-pointer.md |
| P17-05 | arm64 latency of RiskEngine.evaluate for a manual intent | .cache/p17-design/PLAN.md :1079, :1688, :1884 | NOT WEB-VERIFIABLE (needs the FN6 arm64 probe) | P17-05-arm64-evaluate-latency.md |
| P17-06 | iOS trust of a private CA with an IP SAN | .cache/p17-design/PLAN.md :1307, :1882; AMENDMENT 3 FN17/FN34 (:1938, :1950) | NOT WEB-VERIFIABLE (the IP-SAN and nameConstraints acceptance needs his iPhone pairing test at FN35; Apple's certificate rules are VERIFIED, see the evidence file) | P17-06-ios-private-ca-trust.md |
| P17-07 | rewrite-timestamp with Docker Desktop's containerd store, and bit-identical rebuilds | .cache/p17-design/PLAN.md :1515, :1892 | STILL UNVERIFIED (settled by FN30's two --no-cache builds on the laptop) | P17-07-buildx-rewrite-timestamp.md |
| P17-08 | compression.zstd in the Python 3.14 base image | .cache/p17-design/PLAN.md :1553, :1893 | VERIFIED | P17-08-python-compression-zstd.md |
| P17-09 | RouterOS /tool/e-mail tls=yes means STARTTLS required | .cache/p17-design/PLAN.md :1570 (tls part) | VERIFIED | P17-09-routeros-email-tls-yes.md |
| P17-10 | The trust store behind /tool/e-mail certificate-verification=yes | .cache/p17-design/PLAN.md :1570 (certificate part), :1862 | VERIFIED (mechanism; the presence of the smtp.gmail.com root in /certificate/builtin is a router read in RS0) | P17-10-routeros-email-trust-store.md |
| P17-11 | /system/ntp/client status values | .cache/p17-design/PLAN.md :1573, :1858 | VERIFIED | P17-11-routeros-ntp-status-values.md |
| P17-12 | Portal CPU, memory and loop lag on the CCR2116 | .cache/p17-design/PLAN.md :1687, :1883 | NOT WEB-VERIFIABLE (needs the FN14 probe and FN35 measurement on the router) | P17-12-portal-cpu-on-ccr2116.md |
| P17-13 | The core memory baseline | .cache/p17-design/PLAN.md :1705 | NOT WEB-VERIFIABLE (needs the B12 measurement on the router) | P17-13-core-memory-baseline.md |
| P17-14 | The consumer Gmail sending limit | .cache/p17-design/PLAN.md :1743, :1900, AMENDMENT 3 :1948 | VERIFIED | P17-14-gmail-sending-limit.md |
| P17-15 | Gmail app-password availability | .cache/p17-design/PLAN.md :1900; :116, :1787 (the two app passwords) | VERIFIED (the rules; whether HIS sender account qualifies is NOT WEB-VERIFIABLE, needs FN34 with his account) | P17-15-gmail-app-passwords.md |
| P17-16 | The token scope of a Gemini CLI / agy login | .cache/p17-design/PLAN.md :1840 (Q22) | VERIFIED (Gemini CLI scopes); agy scopes STILL UNVERIFIED (no official documentation; settled when he logs in to agy with the dedicated Google account) | P17-16-gemini-agy-token-scope.md |
| P17-17 | A closePosition STOP_MARKET algo order while flat | .cache/p17-design/PLAN.md :1851 (with :378, :1499) | NOT WEB-VERIFIABLE (needs the DR-9-V minimal live drill) | P17-17-closeposition-stop-while-flat.md |
| P17-18 | Auto-cancel of a closePosition stop after a TP closes the position | .cache/p17-design/PLAN.md :1852 | NOT WEB-VERIFIABLE (needs the DR-9-V minimal live drill) | P17-18-closeposition-autocancel.md |
| P17-19 | The running and stopped flag names in /container find | .cache/p17-design/PLAN.md :1856 | VERIFIED | P17-19-routeros-container-flags.md |
| P17-20 | /container/set name= and interface= on a stopped container | .cache/p17-design/PLAN.md :1857 | NOT WEB-VERIFIABLE (needs RS0 /console/inspect and the same-version dry run) | P17-20-routeros-set-name-interface-stopped.md |
| P17-21 | Whether container add file= needs the ftp policy | .cache/p17-design/PLAN.md :1859 | NOT WEB-VERIFIABLE (needs the same-version dry run of upgrade.rsc) | P17-21-routeros-file-ftp-policy.md |
| P17-22 | Whether :execute survives closing WinBox | .cache/p17-design/PLAN.md :1860 | NOT WEB-VERIFIABLE (needs the same-version dry run) | P17-22-routeros-execute-survives-winbox.md |
| P17-23 | Whether /container/remove deletes the root-dir | .cache/p17-design/PLAN.md :1861; .cache/linux-design/PLAN.md :733 ("whether /container/remove deletes root-dir only") | NOT WEB-VERIFIABLE (needs a dry run with a throwaway container on 7.24.5) | P17-23-routeros-remove-root-dir.md |
| P17-24 | Whether RouterOS logs /tool/e-mail failures with secrets | .cache/p17-design/PLAN.md :1863 | NOT WEB-VERIFIABLE (needs a failing test send on the router and a log read) | P17-24-routeros-email-failure-logs.md |
| P17-25 | start-on-boot=yes when the NVMe is missing | .cache/p17-design/PLAN.md :1869 | NOT WEB-VERIFIABLE (needs DR-4) | P17-25-routeros-start-on-boot-no-nvme.md |
| P17-26 | Container env values in /export, the binary backup and /system/history | .cache/p17-design/PLAN.md :1870 | NOT WEB-VERIFIABLE (needs the canary probes V1, V2, V6 of FN22) | P17-26-routeros-env-values-exposure.md |
| P17-27 | APC UPS over USB with the RouterOS smart protocol; /system/ups/monitor fields | .cache/p17-design/PLAN.md :1871 | VERIFIED (whether HIS model speaks smart signalling over USB is NOT WEB-VERIFIABLE until RS9) | P17-27-routeros-apc-ups.md |
| P17-28 | Flush honesty of the SanDisk SSD Plus (and of the old USB bridge) | .cache/p17-design/PLAN.md :1872; .cache/linux-design/PLAN.md :734 (USB bridge; superseded by LX AMENDMENT 3) | NOT WEB-VERIFIABLE (needs DR-2, 12 cuts) | P17-28-disk-flush-honesty.md |
| P17-29 | The time from power restore to RUNNING | .cache/p17-design/PLAN.md :1873 | NOT WEB-VERIFIABLE (needs DR-1) | P17-29-power-restore-to-running.md |
| P17-30 | Whether a UPS-empty cold start latches the NVMe | .cache/p17-design/PLAN.md :1874 | NOT WEB-VERIFIABLE (needs DR-6) | P17-30-ups-empty-cold-start-nvme.md |
| P17-31 | The mount options RouterOS uses for nvme1 | .cache/p17-design/PLAN.md :1875 | NOT WEB-VERIFIABLE (needs FN23's mountinfo read at FN35) | P17-31-nvme1-mount-options.md |
| P17-32 | Kernel 5.6.3 backports and the seccomp/io_uring behaviour of Bun, Node and Codex | .cache/p17-design/PLAN.md :1876 | NOT WEB-VERIFIABLE (needs the B12 canaries, FN18, FN35) | P17-32-kernel-seccomp-iouring.md |
| P17-33 | SSE through WireGuard to his phone | .cache/p17-design/PLAN.md :1882 | NOT WEB-VERIFIABLE (needs his phone test at FN35) | P17-33-sse-through-wireguard.md |
| P17-34 | The ACCOUNT_UPDATE field list (no liquidation price) | .cache/p17-design/PLAN.md :1885 | VERIFIED | P17-34-binance-account-update-fields.md |
| P17-35 | Starlette TestClient with httpx2 instead of httpx | .cache/p17-design/PLAN.md :1891 | VERIFIED | P17-35-starlette-testclient-httpx2.md |
| P17-36 | The SQLite version linked by Python in the image | .cache/p17-design/PLAN.md :1894 | VERIFIED (FN23 still records the runtime value of the pinned digest) | P17-36-image-sqlite-version.md |
| P17-37 | healthchecks.io e-mail alerts on the free plan | .cache/p17-design/PLAN.md :1901 (Q9 :1791) | VERIFIED | P17-37-healthchecks-free-email.md |
| P17-38 | The router copy of mirror.py and start-recorder.sh equals the local copies | .cache/p17-design/PLAN.md :204, :1907 | NOT WEB-VERIFIABLE (needs LA-1's SSH diff from the laptop) | P17-38-archive-router-copy.md |
| P17-39 | Re-published archive files: content or only upload time changed | .cache/p17-design/PLAN.md :1908 | NOT WEB-VERIFIABLE (needs LA-1's sha256 comparison) | P17-39-archive-republished-files.md |
| LX-01 | Whether Phase 1-3 defines a core schema for the service to open | .cache/linux-design/PLAN.md :402, :735 | NOT WEB-VERIFIABLE (repository fact; the REPO read says no schema exists today) | LX-01-core-schema-phase-1-3.md |
| LX-02 | Run time of scripts/router_selftest.sh on the CCR2116 | .cache/linux-design/PLAN.md :552 | NOT WEB-VERIFIABLE (needs the user-run kit on the router) | LX-02-router-selftest-runtime.md |
| LX-03 | Value formats of times and memory sizes in /container/add and /container/set | .cache/linux-design/PLAN.md :652, :678 | VERIFIED | LX-03-routeros-value-formats.md |
| LX-04 | The scp path form for RouterOS | .cache/linux-design/PLAN.md :658 | VERIFIED (path form; the upload direction is the mirror form) | LX-04-routeros-scp-path.md |
| LX-05 | The /container/shell argument form | .cache/linux-design/PLAN.md :691 | VERIFIED | LX-05-routeros-container-shell-args.md |
| LX-06 | The semantics of the container dns= property | .cache/linux-design/PLAN.md :707, :733 | VERIFIED | LX-06-routeros-container-dns.md |
| LX-07 | cp314 manylinux aarch64 wheels for every pinned compiled package | .cache/linux-design/PLAN.md :728 | VERIFIED | LX-07-cp314-aarch64-wheels.md |
| LX-08 | The dash here-doc is a pipe | .cache/linux-design/PLAN.md :729 | VERIFIED | LX-08-dash-heredoc-pipe.md |
| LX-09 | /proc/1/environ keeps the original block after sh unsets the variables | .cache/linux-design/PLAN.md :730 | VERIFIED | LX-09-proc-1-environ-after-unset.md |
| LX-10 | Docker Desktop volume fstype shows as ext4 in mountinfo | .cache/linux-design/PLAN.md :731 | NOT WEB-VERIFIABLE (needs a local Docker Desktop run on the laptop) | LX-10-docker-desktop-volume-fstype.md |
| LX-11 | Linux selector-loop transport timings | .cache/linux-design/PLAN.md :732 | NOT WEB-VERIFIABLE (needs the H3 Linux gate runs) | LX-11-selector-loop-timings.md |
| LX-12 | RouterOS stop-time with a caught SIGTERM | .cache/linux-design/PLAN.md :733 (stop-time), R3 :680 | NOT WEB-VERIFIABLE (needs a signal-logging canary container on 7.24.5) | LX-12-routeros-stop-time-sigterm.md |
| LX-13 | healthcheck-cmd user and namespace | .cache/linux-design/PLAN.md :733 | NOT WEB-VERIFIABLE (needs a canary healthcheck that prints id and its namespaces) | LX-13-routeros-healthcheck-user-namespace.md |
| LX-14 | Whether env changes need a restart | .cache/linux-design/PLAN.md :733 | NOT WEB-VERIFIABLE (needs a router test) | LX-14-routeros-env-change-restart.md |
| LX-15 | The tmpfs= property | .cache/linux-design/PLAN.md :733 | VERIFIED | LX-15-routeros-tmpfs-format.md |
| LX-16 | Whether the openssl CLI is in the slim base | .cache/linux-design/PLAN.md :736 | VERIFIED | LX-16-openssl-cli-in-slim-base.md |
