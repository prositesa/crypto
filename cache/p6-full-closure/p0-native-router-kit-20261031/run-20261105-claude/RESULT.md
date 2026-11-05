# P0 run aab47684f6504a208dbec37e8c95d52d on the CCR2116: RED before LISTEN (2026-11-05)

The user ran the commands in the RouterOS terminal; Claude 85437152 coordinated. Router local time is UTC+3.

1. Image: the laptop .cache/router/trader-p0-0.1.0-arm64.tar was copied over scp as trader@trader-test into
   /data/p0-image (router nvme1/test/data/p0-image). Router size 152995840, sha256 33cbd90c...2bce2 (matches KIT.json).
   The user ran `/file/copy` to nvme1/trader-p0-0.1.0-arm64.tar; size 152995840.
2. Kit scripts were copied to /data/p0-kit (router nvme1/test/data/p0-kit); sha256 matches KIT.json.
3. KIT DEFECT 1, `/import` scope: original 01-setup.rsc stopped at line 11 with P0_UPLOAD_EXACT_IMAGE_FIRST.
   `:local tar` from line 10 is lost because /import gives each top-level line its own scope.
   Nothing had been created at that point. Fix: the block wrappers in ../hardware-kit-block-scope-20261105/,
   which are the original bytes inside `{}`.
4. The 01-setup-block run printed P0_CREATED_NOT_STARTED. Both images extracted (17:08:02 to 17:08:48 local); p0a and p0b stopped.
5. KIT DEFECT 2, RUN_DIRECTORY: 02-start-server-block started p0a at 17:10:51 local. serve() created /run/p0/<run_id>,
   then `_run_directory` raised ProbeError RUN_DIRECTORY (p0_probe.py:549, called from 560). Reason:
   RouterOS `/file/add type=directory` made nvme1/test/data/p0 with mode 0777 root:root, but serve() requires the root to be 0755.
   RouterOS also changed the parent nvme1/test/data (trader-test /data) from 0750 to 0777.
   No P0-LISTEN appeared, no client ever started, and no receipt exists.
   Later starts at 17:10:54 and 17:12:39 local ended with FileExistsError on the existing run directory.
   The one-shot session is consumed: a new run_id/image is required.
6. KIT DEFECT 3, rollback: 04-rollback-stopped-block removed p0a, p0b, veth-p0a and veth-p0b. It then stopped with P0_FOREIGN_MOUNT,
   because `/container/mounts/get src` returns the path with a leading "/" (the same form root-dir has), and the script accepts the slash
   only for root-dir. The mount list p0-aab47684 remained at that moment.
7. Evidence kept on the router: the empty run directory nvme1/test/data/p0/aab47684... (1777 root:root), the image copies,
   nvme1/test/p0/{a,b,layers} and the kit copies. Container log excerpt: router-log-p0.txt.
8. Mount cleanup: the user ran a guarded one-liner. It removes the list p0-aab47684 only when its src is nvme1/test/data/p0 or /nvme1/test/data/p0 and its dst is /run/p0. Output: P0_MOUNT_REMOVED.
   Afterwards `/container/print where name~"^p0"` and `/container/mounts/print where list="p0-aab47684"` print nothing.
   The user's RouterOS P0 config is fully removed. Evidence and image files are kept.
   trader-test /data was restored from 0777 to its previous mode 0750 (as trader, the owner).
