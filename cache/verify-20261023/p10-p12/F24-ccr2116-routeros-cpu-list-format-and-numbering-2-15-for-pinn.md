# F24 CCR2116 RouterOS cpu-list format and numbering (2-15) for pinning

| Field | Value |
|---|---|
| Verdict | NOT WEB-VERIFIABLE (needs `/container print detail` and a test value on the router at the OP8 / LX deploy) |
| Plan line(s) | P10 PLAN:2435; P12 PLAN:1516 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |

## Question

What format does RouterOS accept for a container's CPU list, and which numbers do the 16 cores carry?

## Answer

The /container property cpu-list exists ('specifies which CPU cores the container is allowed to run on'); MikroTik does not document its format, the core numbering or the RouterOS version that added it. It pins the whole container, not one process inside it; pinning the scout inside trader-vps is a Linux affinity question within the container's set.

## Sources (official only, unless labelled)

1. https://help.mikrotik.com/docs/spaces/ROS/pages/84901929/Container
   - Quote (words: 11): "specifies which CPU cores the container is allowed to run on"
   - Note: property cpu-list
   - Accessed: 2026-10-23

## What it changes in the plan

None; the deploy check stays. Note the property is per container.
