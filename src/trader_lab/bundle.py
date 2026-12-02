"""Bounded canonical job deliveries; the lab's only filesystem writer (BT8).

The producer seals its actual rows once. The core decoder checks that seal at
the OS boundary. Publishing is durable and exclusive; an existing delivery is
never silently replaced, including after a crash.
"""

import os
from pathlib import Path

from trader_domain.lab_bundle import BUNDLE_ENVELOPE_LINES, JobBundle, decode_bundle

__all__ = ["BUNDLE_ENVELOPE_LINES", "JobBundle", "decode_bundle", "write_bundle"]


def write_bundle(directory: Path, bundle: JobBundle, *, max_bytes: int) -> Path:
    if type(max_bytes) is not int or max_bytes <= 0:
        raise ValueError("bundle output allocation must be explicitly positive")
    name = bundle.job.digest() + ".bundle"
    pending = name + ".pending"
    parent = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    created = False
    try:
        descriptor = os.open(
            pending,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o600,
            dir_fd=parent,
        )
        created = True
        with os.fdopen(descriptor, "wb") as stream:
            written = 0
            for line in bundle.lines():
                written += len(line)
                if written > max_bytes:
                    raise ValueError("bundle output exceeded its admitted allocation")
                stream.write(line)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(pending, name, src_dir_fd=parent, dst_dir_fd=parent, follow_symlinks=False)
        os.fsync(parent)
    finally:
        try:
            if created:
                os.unlink(pending, dir_fd=parent)
                os.fsync(parent)
        finally:
            os.close(parent)
    return directory / name
