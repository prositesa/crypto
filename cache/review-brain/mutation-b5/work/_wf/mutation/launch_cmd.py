"""Host side: run one review script of _wf/mutation in the runner image, the COPY mounted at /src.

C:/Python314/python.exe -I .cache/review-brain/mutation/work/_wf/mutation/launch_cmd.py NAME SCRIPT [ARGS...]

Same container rules as launch.py (no network, uid 1000, 4 GiB, --rm, never builds an image).
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE.parent.parent
BASE = WORK.parent
sys.path.insert(0, str(WORK))

from scripts import linux_gate as g  # noqa: E402


def main() -> int:
    name, script, *args = sys.argv[1:]
    assert g.ROOT == WORK, (g.ROOT, WORK)
    tag, _ = g.runner_tag("amd64")
    if not g._image_exists(tag):
        print(f"runner image {tag} is missing; not building it")
        return 3
    rest = [g.VENV_PYTHON, "-I", f"/src/_wf/mutation/{script}", *args]
    spec = g.ContainerSpec(
        image=tag,
        command=g.inner_command("run", rest=rest),
        network=False,
        mounts=(g.source_mount(g.ROOT), g.Mount(target=g.SCRATCH)),
        labels=g._labels("review-brain-mutation-b5", name),
    )
    log = BASE / "logs" / f"{name}.log"
    print(f"running {name} in {tag}; log {log}", flush=True)
    outcome = g.run_container(spec, log, 3 * 3600)
    print(f"container {outcome.name} exit {outcome.exit_code} timed_out {outcome.timed_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
