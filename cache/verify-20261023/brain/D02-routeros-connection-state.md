# D02 RouterOS 7.24.5: connection-state in filter add

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 239, 247, 1486
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **VERIFIED**

## Question

Is `connection-state=new` a valid matcher of `/ip/firewall/filter add` on 7.24.x?

## Answer

Yes. The 7.24 CLI reference lists `connection-state` with the states invalid, established, related, new and untracked; the 7.24 filter guide uses `connection-state=established,related`.

## Sources (accessed 2026-10-23)

- https://manual.mikrotik.com/docs/7.24/cli-reference/ip/firewall/filter
  - quote: "connection-state super { ! , state: ubit (invalid, established, related, new, untracked) }"

## Plan impact

None. BR2 `connection-state=new` (line 247) stands; line 239 is settled.
