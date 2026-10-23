# D01 RouterOS 7.24.5: DNS names in address lists

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 72, 238, 1486
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **VERIFIED**

## Question

On RouterOS 7.24.5, may /ip/firewall/address-list entries be DNS names, resolved into dynamic entries that exports do not keep and a reboot clears?

## Answer

Yes. The 7.24 CLI reference accepts a DNS name in `address`. The 7.25 reference describes the behaviour: one dynamic entry per A record (the name as comment), re-resolved when the record expires; dynamic entries are not saved in the configuration or in exports, and a reboot clears them (the name entry itself is kept). The 7.24 page is silent on those details; nothing in the 7.24 to 7.26 pages marks a behaviour change.

## Sources (accessed 2026-10-23)

- https://manual.mikrotik.com/docs/7.24/cli-reference/ip/firewall/address-list
  - quote: "A single IP address or range of IPs to add to the address list, or a DNS name."
- https://manual.mikrotik.com/docs/7.25/cli-reference/ip/firewall/address-list/
  - quote: "Dynamic entries are not saved in the configuration or in exports, and a reboot clears them."

## Plan impact

None to the commands. Line 72's "UNVERIFIED on 7.24.5" and line 238 are settled; BR2 address-list lines stay. The pre-block `/console/inspect` check remains the general habit.
