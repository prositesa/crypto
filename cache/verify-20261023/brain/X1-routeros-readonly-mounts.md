# X1 Incidental: read-only container mounts exist on 7.24

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 70 (not marked UNVERIFIED); AMENDMENT 6 line 1565
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **CONTRADICTED**

## Question

Does RouterOS 7.24 offer read-only container mounts?

## Answer

Yes: /container/mounts has `mode` rw | ro | rw,noexec | ro,noexec in the 7.24 CLI reference. The line-70 summary (from the older help.mikrotik.com page) says no read-only-mount control is documented; that is outdated for 7.24.

## Corrected fact

RouterOS 7.24 documents read-only mounts (`mode=ro`, also `ro,noexec`).

## Sources (accessed 2026-10-23)

- https://manual.mikrotik.com/docs/7.24/cli-reference/container/mounts
  - quote: "mode enum (rw | ro | rw,noexec | ro,noexec)"

## Plan impact

BR3 and the AMENDMENT 6 read-only link/sbrel mount can use `mode=ro` (check with inspect).
