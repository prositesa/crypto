# P17-21 Whether container add file= needs the ftp policy

- Plan line(s): .cache/p17-design/PLAN.md :1859
- Plan text: :1859 "whether container add with file= needs the ftp policy;"
- Question: Does a script that runs /container/add file=... need the ftp policy?
- Answer: Not documented for containers. The user-policy page says the ftp policy grants reading, writing and erasing files, which suggests a script reading an image file may need it.
- Sources (official; accessed 2026-10-23):
  - https://manual.mikrotik.com/docs/7.24/authentication-authorization-accounting/user/
    Quote: "Allows reading/writing/erasing files and to transfer files from/to the router."
- Date: 2026-10-23
- Verdict: NOT WEB-VERIFIABLE (needs the same-version dry run of upgrade.rsc)
- What it changes in the plan: Until the dry run shows otherwise, give the script that runs container add file= the ftp policy with read, write and test.
