# Measured parent-only repair proposal

One official read-only Gate cc65/test2 observation measured /data/test-runs as
1000:1000 mode0700 and .runner.lock as Root0:0 mode0600 nlink1. Archive:
91789e7cdb6c1b31b20528b389adf9fea90052666c0610e81df274d91d741017.
The original Gate80573 producer also fixes ROUTER_UID=1000 and creates the runs
directory through AS_TESTER with umask077. This is measured support for changing
only the parent ownership predicate to paired Root0 or tester1000.

The lockfile Root0/nlink1/0600 predicate remains raw-exact. UID1000 lockfiles
remain refused. All remaining helper bytes, namespace Root rules, fd/inode
custody, flock/record/dead-owner guards, complete rechecks, time budgets, CLEAN,
ACK and original 47 controls are unchanged. Old899/tool899 are retained,
unapproved, and must not be applied.

Prepared DATA controls exercise the consumed parent predicate for paired1000,
foreign1001, mixed owner pairs, writable modes and wrong type. Lock controls use
Root0 for causal nlink/mode/type failures and separately reject tester1000.
AST/Ruff/Mypy2 and private-index apply/inverse only; all runtime UNRUN.

P6 must adopt under source custody, obtain same privileged exact-source CLOSED0,
then tool owner must update the single finite consumer hash and run existing
tool controls/review, then official affected B plus tool-required A. No SSH,
native census, retirement or acceptance is authorized by this cache packet.
