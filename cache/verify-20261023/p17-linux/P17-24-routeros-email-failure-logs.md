# P17-24 Whether RouterOS logs /tool/e-mail failures with secrets

- Plan line(s): .cache/p17-design/PLAN.md :1863
- Plan text: :1863 "whether RouterOS logs /tool/e-mail failures with secrets."
- Question: Can a failed /tool/e-mail send write the password or other secrets into the RouterOS log?
- Answer: Not documented; the e-mail page only marks the password property as sensitive.
- Sources: none (no public source can settle this; see the verdict).
- Date: 2026-10-23
- Verdict: NOT WEB-VERIFIABLE (needs a failing test send on the router and a log read)
- What it changes in the plan: None.
