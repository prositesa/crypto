# P17-22 Whether :execute survives closing WinBox

- Plan line(s): .cache/p17-design/PLAN.md :1860
- Plan text: :1860 "whether :execute survives closing WinBox;"
- Question: Does a script started with :execute keep running after the WinBox session that started it closes?
- Answer: The 7.24 scripting manual says :execute runs the script in the background as a job (removable with /system script job remove); it does not say whether the job outlives the session.
- Sources (official; accessed 2026-10-23):
  - https://manual.mikrotik.com/docs/7.24/developer-guides/scripting/
    Quote: "Execute the script in the background."
- Date: 2026-10-23
- Verdict: NOT WEB-VERIFIABLE (needs the same-version dry run)
- What it changes in the plan: None. If it does not survive, start upgrade.rsc from a one-shot /system/scheduler entry instead.
