# P17-37 healthchecks.io e-mail alerts on the free plan

- Plan line(s): .cache/p17-design/PLAN.md :1901 (Q9 :1791)
- Plan text: :1901 "Whether healthchecks.io can alert by e-mail on the free plan"
- Question: Can the free healthchecks.io plan alert by e-mail?
- Answer: Yes. The free Hobbyist plan monitors 20 jobs with 100 log entries each; e-mail is one of the integrations; only SMS, WhatsApp and phone calls have per-plan monthly quotas (none on Hobbyist).
- Sources (official; accessed 2026-10-23):
  - https://healthchecks.io/
    Quote: "Monitor 20 cron jobs for free. No credit card required."
  - https://healthchecks.io/docs/configuring_notifications/
    Quote: "Healthchecks.io sets a quota on the maximum number of SMS, WhatsApp, and phone-call notifications"
- Date: 2026-10-23
- Verdict: VERIFIED
- What it changes in the plan: None; Q9 and RS10 stand (e-mail alerts only; no SMS on the free plan).
