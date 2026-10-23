# D10 Container kernel version (older than 5.8)

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 66, 86, 1488
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **VERIFIED**

## Question

Is the RouterOS container kernel older than 5.8?

## Answer

Yes: RouterOS 7.x uses Linux 5.6.3 (official). The router captures agree: `uname` in trader-vps reported 5.6.3 (REPO .cache/brain-design/captures/agy/00-environment.txt; .cache/ai-tools/dsh-account-router-20261021/router-readonly-facts.json).

## Sources (accessed 2026-10-23)

- https://help.mikrotik.com/docs/spaces/ROS/pages/19136707/Software+Specifications
  - quote: "RouterOS version 7.x uses 5.6.3"

## Plan impact

Line 66 and the kernel half of line 1488: "older than 5.8 is inferred" becomes "5.6.3". The sandbox-off decisions stand. The page size remains open (D11).
