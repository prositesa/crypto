PREPARED ONLY: no runtime delivery.json, ACK, router call, effect or cleanup performed.

Parent owns execution authorization and supplies actual delivery.json only after
cc65 official full-pre-gate affected B / required A GREEN, successful archived
fresh census, and P6 Root inspecting actual census/original failure evidence and
authoring the canonical eight-field ACK through the existing owner handoff.
No new provenance/authentication protocol and no approval boolean is accepted.

Required actual delivery.json structure (all pins are actual persisted file SHA256):
  format: p7.central-clock-retirement-delivery.v1
  label: fresh P7-CLI-RETIRE-CC65-TEST2-... (maximum 64 ASCII label characters)
  census_delivery: {path: sibling census operation delivery.json, sha256: actual}
  census_driver: {path: sibling census operation run_census.py, sha256: actual final}
  census_result: {path: sibling census operation CENSUS_RESULT.json, sha256: actual}
  root_ack: {path: actual P6 Root-authored ACK supplied through owner handoff, sha256: actual}

The sibling is disposition-central-clock-read-profile-execution-20261124.
The driver requires the actual census result's archive SHA, byte CRC, exact three
census input files/report/log, archived final driver/delivery/terminal receipt and
router load observations. It reuses the existing publication response, source
review696970d8, original helper72f/native5053/tool43acd/C11, and exact-source
official qualification evidence. There is no Git-network lookup or test replay.

The official helper parses the ACK: exactly format/run/target/dev/ino/census_sha256/
program_sha256/source_head, sorted compact ASCII, no newline, no duplicate fields.
Preparation never generates ACK bytes. The actual ACK and three census files are
copied as unchanged DATA bytes into this new owned evidence directory after all
source archive checks, leaving original archived evidence untouched.

Future parent-authorized command only:
  C:/Python314/python.exe -I -B <this directory>/run_retire.py

Official effect is solely r.run_receipted on a new exact clean detached cc65
metadata freeze, router-cli-incident-retire --phase retire --evidence NEWDIR
--root-ack NEWDIR/root-ack.json. The helper hard-codes test2; it has no --target
option. Router load reads use only the same official Gate RouterLink test2 and
exact "cat /proc/loadavg /proc/meminfo" with 15-second timeout. The native helper
retains its original fresh-fact/lock rechecks, 20-second transport, bounded own
cleanup session, original historical80573/8bcc/sys.executable/_ROOT_ROLE_CLEAN.
Only identity/test_host/test_port metadata are read from canonical manifest; no
key bytes or production fields are copied.

The nominal receipt return3 is preserved separately from actual terminal child
exit0, source identity, RETIRED/namespace_removed=true report, exact original CLEAN
and CLI-INCIDENT-RETIRED log markers. No pytest/native55/phase acceptance is claimed.
Any unknown child, source failure, post-load failure, archive or lock uncertainty
retains the new freeze. Official q.archive_logs performs byte readback/CRC before
official q.cleanup can remove ONLY the new owned metadata freeze. Old 81dd freeze,
inputs and original e4bf5954 archive are never removed by this driver. Parent may
consider their separate cleanup only after actual retirement evidence inspection.
