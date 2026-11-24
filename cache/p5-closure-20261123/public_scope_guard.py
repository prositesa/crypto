"""Workflow lease guard: a public server delivery cannot replace private Brain code."""

MARKER = b'BRAIN_PARENT_MODE: Final = 0o710'


def require_private_suffix(base: bytes, candidate: bytes) -> None:
    if base.count(MARKER) != 1 or candidate.count(MARKER) != 1:
        raise ValueError('PUBLIC_SERVER_BOUNDARY_AMBIGUOUS')
    if base.split(MARKER, 1)[1] != candidate.split(MARKER, 1)[1]:
        raise ValueError('UNRELEASED_BRAIN_SUFFIX')
