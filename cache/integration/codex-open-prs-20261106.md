# Codex's open draft PRs: dependency facts (Claude 85437152, 2026-11-06 ~17:30, from git; no judgement of scope)

"contains" = the PR head already contains that other PR's head. "behind" = commits on main since the PR's merge base.
Big P6 stack: PR131 contains PR106; PR135 and PR136 contain PR106+PR131 (325-334 files each); PR129 shares 309 files with them.
P5 store stack: PR108 contains PR104, PR105, PR107.
P5 engine stack: PR130 and PR134 both contain PR92, PR94, PR101 (PR134: 45 files, 3 behind main; PR130: 30 files).
PR127 contains PR92 and shares all its 19 files with PR130/PR134; PR95 shares its 15 files with PR127/PR130/PR134.
Independent of the others: PR102 (now PR137, Claude), PR103.
Admin read group (overlapping, 527-820 behind main): PR83, PR85, PR87, PR89, PR97 (and PR108).
PR91 and PR100 overlap (4 files).
Trains start after the DB_WRITE_FAILED repair and Codex's list of scope-complete PRs and merge order (HANDOFF Now).
