# LX-15 The tmpfs= property

- Plan line(s): .cache/linux-design/PLAN.md :733
- Plan text: :733 "dns= and tmpfs=;"
- Question: What does tmpfs= take?
- Answer: Temporary filesystem mount points written size@dir, for example 64M@/tmp (7.24 manual); the CLI type is dst, size and mode.
- Sources (official; accessed 2026-10-23):
  - https://manual.mikrotik.com/docs/7.24/containers/
    Quote: "Temporary filesystem mount points for the container. Format: size@dir"
- Date: 2026-10-23
- Verdict: VERIFIED
- What it changes in the plan: None; where the image needs a tmpfs, write tmpfs=64M@/tmp style values.
