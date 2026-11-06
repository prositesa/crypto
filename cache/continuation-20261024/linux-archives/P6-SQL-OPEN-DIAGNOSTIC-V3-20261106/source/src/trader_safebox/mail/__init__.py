"""The safe box's e-mail: identity, closed templates, sanitizer, budgets, outbox, SMTP (task SI7).

Owner document: .cache/si-design/PLAN.md 4.17 (e-mails are rendered and sent by sbox) and task SI7
    (P17 FN12's sender is implemented here; FN12 keeps its queue semantics and templates,
    retargeted).

Modules:
* ``identity``: sbox.db mail_identity (the one recipient, the sender, the SMTP host), attested;
* ``templates``: the closed schemas of data/templates.toml and the rendering (phrase first);
* ``sanitize``: folding, the AI_TEXT sanitizer and the safe-box marker check;
* ``budget``: the rolling 24 h budgets (core bucket, URGENT reserve and dedup, batch, sbox reserve);
* ``queue``: the outbox (receipts queued in their act's transaction) and the mailer;
* ``smtp``: submission on 587 with STARTTLS only.
"""
