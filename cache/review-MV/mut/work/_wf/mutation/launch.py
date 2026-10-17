"""Host side: run one mutation batch in the Linux runner image with the COPY mounted at /src.

C:/Python314/python.exe -I .cache/review-MV/mut/work/_wf/mutation/launch.py BATCH [IDS...]

Uses the copy's scripts/linux_gate.py (slot semaphore, docker create/start, --network none,
--user 1000:1000, --memory 4g, --rm --init --pull=never). Never builds an image: the runner image
of the tree must exist already. Adapted from .cache/review-linux/mut-l1l5/tools/launch.py.
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE.parent.parent  # .../review-MV/mut/work
BASE = WORK.parent
sys.path.insert(0, str(WORK))

from scripts import linux_gate as g  # noqa: E402


def main() -> int:
    batch = sys.argv[1]
    ids = sys.argv[2:]
    assert g.ROOT == WORK, (g.ROOT, WORK)
    tag, _ = g.runner_tag("amd64")
    if not g._image_exists(tag):
        print(f"runner image {tag} is missing; not building it")
        return 3
    rest = [g.VENV_PYTHON, "-I", "/src/_wf/mutation/driver.py", f"/src/_wf/mutation/{batch}.json",
            *ids]
    spec = g.ContainerSpec(
        image=tag,
        command=g.inner_command("run", rest=rest),
        network=False,
        mounts=(g.source_mount(g.ROOT), g.Mount(target=g.SCRATCH)),
        labels=g._labels("review-mv-mut", batch),
    )
    logs = BASE / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    suffix = "-" + "-".join(ids) if ids else ""
    log = logs / f"{batch}{suffix}.log"
    print(f"running {batch} in {tag}; log {log}", flush=True)
    outcome = g.run_container(spec, log, 4 * 3600)
    print(f"container {outcome.name} exit {outcome.exit_code} timed_out {outcome.timed_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
