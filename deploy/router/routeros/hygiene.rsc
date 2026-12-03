# Phase 18 / FN22. USER ONLY. Do not import this file as a batch.
# Run one reviewed block at a time after inspecting its syntax on RouterOS 7.25.
# No command here reads, exports, copies or hashes an existing credential.
# Agent execution and acceptance: NOT PERFORMED.
:error "P18_USER_ONLY_SELECT_ONE_REVIEWED_BLOCK"

# FN22-ROUTER: router administration and exposure
# RUN (user, syntax inspection only):
# /console/inspect request=syntax path=container,envs,print
# /console/inspect request=syntax path=ip,service,print
# /console/inspect request=syntax path=ip,firewall,filter,print
# /console/inspect request=syntax path=system,backup,save
# DO NOT RUN until the actual print schema confirms the restricted property list:
# /container/envs/print proplist=list,key
# Never replace that with detail, as-value, show-sensitive or an unrestricted env print.
# If the property-list form is unsupported, use the reviewed names-only loop below;
# it gets only list/key, never value. Inspect its two get forms before running it.
# :foreach item in=[/container/envs/find] do={:put ("list=" . [/container/envs/get $item list] . " key=" . [/container/envs/get $item key])}

# FN22-BACKUP: user creates an encrypted backup in the native Backup dialog.
# Select AES-SHA256, set the password privately, leave "Don't Encrypt" off.
# Download it to the user's protected off-router destination; do not send it to an agent.
# Do not create a plaintext export or a backup on nvme1/history for this check.
# No password, key, backup content or credential-bearing export is a receipt.

# FN22-EGRESS: source and current rule order must be checked before a changing block exists.
# sbox hosts/ports come from src/trader_safebox/data/egress.toml, including mail only there.
# trader-vps is port-only: TCP443, DNS and NTP; it has no SMTP allowance.
# Preserve SSH/VPN management and all existing accepted/established flows.
# The final rule block must bind the actual sbox/vps source interfaces/addresses and precede
# their final drop, with C-S7 off-list refusal and allowed-host positive evidence.
# No guessed source address/interface or blanket firewall replacement is supplied.

# FN22-WAN: user checks from an external connection, not the home/VPN network.
# The router/container management and portal ports must be unreachable from WAN.
# The paired laptop/phone VPN path must still reach the intended portal.
# Record only target role, port, allowed/refused and UTC time; no keys or raw configuration.

# FN22-CANARY: V1/V2/V6 use a throwaway list/value only, never a production bootstrap value.
# Prepare a separate reviewed canary block after the actual 7.25 syntax/rule inventory.
# Inspect only canary presence in nvme1, export variants, history and logs, returning booleans.
# Do not show/export the real container envs or send transcript/config/backup contents.
# Remove only the verified, specifically owned throwaway artifacts after retaining the result.

# Primary references (documentation facts only; actual 7.25 device syntax remains USER ONLY):
# https://manual.mikrotik.com/docs/7.25/cli-reference/console/inspect/
# https://manual.mikrotik.com/docs/7.25/cli-reference/container/
# The unversioned manual currently selects 7.26; it is not 7.25 execution evidence.
# Never print container env/env-current/config-json/cmd fields; they may hold credentials.
# https://manual.mikrotik.com/docs/7.25/getting-started/configuration-management/backup/
