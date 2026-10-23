# LX-10 Docker Desktop volume fstype shows as ext4 in mountinfo

- Plan line(s): .cache/linux-design/PLAN.md :731
- Plan text: :731
- Question: What filesystem type does a Docker Desktop volume show inside the gate container?
- Answer: Not documented by Docker; a local docker run reading /proc/self/mountinfo answers it.
- Sources: none (no public source can settle this; see the verdict).
- Date: 2026-10-23
- Verdict: NOT WEB-VERIFIABLE (needs a local Docker Desktop run on the laptop)
- What it changes in the plan: None.
