Bounded candidate RETURN requested for `src/trader/sys/service/paper_protection_source.py`.

Before SHA256: `9bc29c5180fa068ba80d69a1d586c4505fa432d546a56097f20ee6515f53eedf`.
Candidate SHA256: `0c32515de104ba8d21b9eb2954edfafb1a47df3f3df0e5186ccb292fbb3d28ed`.

Only `_stage_current` accepts an explicit deadline while defaulting to the original
stage deadline, and `outcome_payload` passes its already-authenticated recording
capture deadline. All binding/revocation/caller/closing checks remain. Exactly ONE
stage check supplies this override: already completed FULL outcome serialization.
All other stage checks retain original arguments/deadlines. Companion P5-owned
FinancialSource/records callbacks forward `captured.deadline_ns`; existing actual
capture deadline/Root/machine/lease checks remain unchanged.

No tracked file was edited. P6-return.patch is isolated for ownership review and
must not be adopted until Root obtains the actual lease/RETURN. This does not
extend wire/verification/protection deadlines or grant subsequent stage permission.
