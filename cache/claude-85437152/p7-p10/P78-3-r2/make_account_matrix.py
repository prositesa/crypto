"""P78-3 T3: write tests/unit/brain/data/account_entry_matrix.json; expectations typed by hand."""

import json
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
CLAUDE, AGY = "claude_cli", "agy_cli"
UID = {CLAUDE: 1101, AGY: 1102}
DIVERGE = "ancestor_owner"


def state(kind: str, mode: str | None, owner: str, *, symlink: bool = False) -> dict[str, object]:
    return {"exists": True, "symlink": symlink, "kind": kind, "mode": mode, "owner": owner}


MISSING = {"exists": False, "symlink": False, "kind": "none", "mode": None, "owner": "unknown"}
LINK = state("none", "0777", "account", symlink=True)

rows: list[dict[str, object]] = []


def row(rid: str, provider: str, entry: str, st: dict[str, object] | None, oracle: str | None,
        helper: str | None = "same", uid: int | None = None) -> None:
    rows.append(
        {
            "id": rid,
            "provider": provider,
            "entry": entry,
            "owner_uid": UID[provider] if uid is None else uid,
            "state": st,
            "expect": {"oracle": oracle, "helper": oracle if helper == "same" else helper},
        }
    )


for provider, tag in ((CLAUDE, "c"), (AGY, "g")):
    a = f"{tag}-ancestor"
    row(f"{a}-root-0755", provider, "ancestor", state("dir", "0755", "root"), None)
    row(f"{a}-root-0711", provider, "ancestor", state("dir", "0711", "root"), None)
    row(f"{a}-missing", provider, "ancestor", MISSING, "ancestor_missing")
    row(f"{a}-symlink", provider, "ancestor", state("none", "0777", "root", symlink=True), "ancestor_symlink")
    row(f"{a}-file", provider, "ancestor", state("file", "0755", "root"), "ancestor_not_dir")
    row(f"{a}-other-owner", provider, "ancestor", state("dir", "0755", "other"), "ancestor_owner")
    row(f"{a}-unknown-owner", provider, "ancestor", state("dir", "0755", "unknown"), "ancestor_owner")
    row(f"{a}-group-writable", provider, "ancestor", state("dir", "0775", "root"), "ancestor_mode")
    row(f"{a}-other-writable", provider, "ancestor", state("dir", "0757", "root"), "ancestor_mode")
    row(f"{a}-sticky", provider, "ancestor", state("dir", "1755", "root"), "ancestor_mode")
    row(f"{a}-setgid", provider, "ancestor", state("dir", "2755", "root"), "ancestor_mode")
    row(f"{a}-setuid", provider, "ancestor", state("dir", "4755", "root"), "ancestor_mode")
    row(f"{a}-no-traverse-0750", provider, "ancestor", state("dir", "0750", "root"), "ancestor_mode")
    row(f"{a}-no-traverse-0700", provider, "ancestor", state("dir", "0700", "root"), "ancestor_mode")
    row(f"{a}-unknown-mode", provider, "ancestor", state("dir", None, "root"), "ancestor_mode")
    # The one pinned divergence (design P78-2 D1 item 1): the oracle accepts an ancestor owned
    # by the account uid, the root helper's union rule refuses every ancestor root does not own.
    row(f"{a}-account-0700", provider, "ancestor", state("dir", "0700", "account"), None, DIVERGE)
    row(f"{a}-account-0755", provider, "ancestor", state("dir", "0755", "account"), None, DIVERGE)
    # P78-3 review: an account-owned ancestor needs ITS OWNER's traverse bit (0655 gives others
    # one, not the owner); the helper refuses it by owner before any mode, so it diverges too.
    row(f"{a}-account-no-traverse-0600", provider, "ancestor", state("dir", "0600", "account"),
        "ancestor_mode", DIVERGE)
    row(f"{a}-account-no-traverse-0655", provider, "ancestor", state("dir", "0655", "account"),
        "ancestor_mode", DIVERGE)
    # Two faults at once pin the order of the checks: the owner before the mode.
    row(f"{a}-other-owner-0777", provider, "ancestor", state("dir", "0777", "other"), "ancestor_owner")

    h = f"{tag}-home"
    row(f"{h}-0700", provider, "home", state("dir", "0700", "account"), None)
    row(f"{h}-0710", provider, "home", state("dir", "0710", "account"), "account_dir_mode")
    row(f"{h}-0755", provider, "home", state("dir", "0755", "account"), "account_dir_mode")
    row(f"{h}-0500", provider, "home", state("dir", "0500", "account"), "account_dir_mode")
    row(f"{h}-sticky-1700", provider, "home", state("dir", "1700", "account"), "account_dir_mode")
    row(f"{h}-missing", provider, "home", MISSING, "account_dir_missing")
    row(f"{h}-symlink", provider, "home", LINK, "account_dir_symlink")
    row(f"{h}-file", provider, "home", state("file", "0700", "account"), "account_dir_not_dir")
    row(f"{h}-root-owner", provider, "home", state("dir", "0700", "root"), "account_dir_owner")
    row(f"{h}-other-owner", provider, "home", state("dir", "0700", "other"), "account_dir_owner")
    row(f"{h}-unknown-owner", provider, "home", state("dir", "0700", "unknown"), "account_dir_owner")
    # Two faults at once pin the order of the checks: the kind before the mode, the mode before
    # the owner.
    row(f"{h}-file-0644", provider, "home", state("file", "0644", "account"), "account_dir_not_dir")
    row(f"{h}-0755-other-owner", provider, "home", state("dir", "0755", "other"), "account_dir_mode")

    dirs = ("dir1",) if provider == CLAUDE else ("dir1", "dir2")
    for entry in dirs:
        d = f"{tag}-{entry}"
        row(f"{d}-0700", provider, entry, state("dir", "0700", "account"), None)
        row(f"{d}-0750", provider, entry, state("dir", "0750", "account"), "account_dir_mode")
        row(f"{d}-0600", provider, entry, state("dir", "0600", "account"), "account_dir_mode")
        row(f"{d}-sticky-1700", provider, entry, state("dir", "1700", "account"), "account_dir_mode")
        row(f"{d}-missing", provider, entry, MISSING, "account_dir_missing")
        row(f"{d}-symlink", provider, entry, LINK, "account_dir_symlink")
        row(f"{d}-fifo", provider, entry, state("fifo", "0700", "account"), "account_dir_not_dir")
        row(f"{d}-root-owner", provider, entry, state("dir", "0700", "root"), "account_dir_owner")
        row(f"{d}-other-owner", provider, entry, state("dir", "0700", "other"), "account_dir_owner")
        row(f"{d}-file-0644", provider, entry, state("file", "0644", "account"), "account_dir_not_dir")
        row(f"{d}-0750-root-owner", provider, entry, state("dir", "0750", "root"), "account_dir_mode")
        row(f"{d}-0755-other-owner", provider, entry, state("dir", "0755", "other"), "account_dir_mode")

    u = f"{tag}-auth"
    row(f"{u}-0600", provider, "auth", state("file", "0600", "account"), None)
    row(f"{u}-0400", provider, "auth", state("file", "0400", "account"), None)
    row(f"{u}-0644", provider, "auth", state("file", "0644", "account"), "auth_mode")
    row(f"{u}-0640", provider, "auth", state("file", "0640", "account"), "auth_mode")
    row(f"{u}-0700", provider, "auth", state("file", "0700", "account"), "auth_mode")
    row(f"{u}-sticky-1600", provider, "auth", state("file", "1600", "account"), "auth_mode")
    row(f"{u}-unknown-mode", provider, "auth", state("file", None, "account"), "auth_mode")
    row(f"{u}-missing", provider, "auth", MISSING, "auth_missing")
    row(f"{u}-symlink", provider, "auth", LINK, "auth_symlink")
    row(f"{u}-dir", provider, "auth", state("dir", "0600", "account"), "auth_not_file")
    row(f"{u}-fifo", provider, "auth", state("fifo", "0600", "account"), "auth_not_file")
    row(f"{u}-root-owner", provider, "auth", state("file", "0600", "root"), "auth_owner")
    row(f"{u}-other-owner", provider, "auth", state("file", "0600", "other"), "auth_owner")
    row(f"{u}-unknown-owner", provider, "auth", state("file", "0600", "unknown"), "auth_owner")
    row(f"{u}-dir-0755", provider, "auth", state("dir", "0755", "account"), "auth_not_file")
    row(f"{u}-0644-other-owner", provider, "auth", state("file", "0644", "other"), "auth_mode")
    row(f"{u}-0644-root-owner", provider, "auth", state("file", "0644", "root"), "auth_mode")

    row(f"{tag}-account-uid-root", provider, "account_uid", None, "account_uid", uid=0)
    # P78-3 review: a negative uid and a JSON true (a bool is an int in Python) are no owner.
    row(f"{tag}-account-uid-negative", provider, "account_uid", None, "account_uid", uid=-1)
    row(f"{tag}-account-uid-bool", provider, "account_uid", None, "account_uid", uid=True)

body = {
    "format": 1,
    "title": "account-metadata oracle matrix of the Claude and agy account homes",
    "source": (
        "brain plan B6 and AMENDMENT 6; P78-2 design note D1 (item 1: the union ancestor rule "
        "and its one divergence) and task T3; the prep modules of providers/claude and "
        "providers/gemini are the oracle"
    ),
    "entries": {
        "ancestor": "a directory above the account home (claude's ancestor judge for both)",
        "home": "the account home /home/ai/<id> (claude's account-directory judge for both)",
        "dir1": "the first private directory below the home (claude .claude, agy .gemini)",
        "dir2": "agy's second private directory (.gemini/antigravity-cli)",
        "auth": "the sign-in entry below the last private directory",
        "account_uid": (
            "the declared account owner itself (uid 0, a negative uid and a bool are refused "
            "before any lstat)"
        ),
    },
    "owners": {
        "account": "owner_uid",
        "root": 0,
        "other": "a third uid",
        "unknown": "no owner reported",
    },
    "consumers": (
        "tests/unit/brain/test_account_matrix.py checks expect.oracle against the prep judges; "
        "ROOT's R5 helper test checks expect.helper against the helper's judge (P78-4)"
    ),
    "rows": rows,
}
path = ROOT / "tests" / "unit" / "brain" / "data" / "account_entry_matrix.json"
path.write_bytes((json.dumps(body, indent=1) + "\n").encode("ascii"))
print(len(rows), "rows")
