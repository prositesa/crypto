# P17-14 The consumer Gmail sending limit

- Plan line(s): .cache/p17-design/PLAN.md :1743, :1900, AMENDMENT 3 :1948
- Plan text: :1743 "The consumer Gmail sending limit (about 500 a day) is UNVERIFIED but far above this."
- Question: What is the daily sending limit of a personal Gmail account, and what happens when it is exceeded?
- Answer: More than 500 recipients in one message, or more than 500 e-mails sent in a day, hits the limit; sending is possible again within 1 to 24 hours. Work and school accounts have separate rules. The program and the router share this one limit because both send from the same sender mailbox.
- Sources (official; accessed 2026-10-23):
  - https://support.google.com/mail/answer/22839?hl=en
    Quote: "more than 500 emails sent in a day"
- Date: 2026-10-23
- Verdict: VERIFIED
- What it changes in the plan: None; :1743 and the AMENDMENT 3 DOC citation (:1948) stand.
