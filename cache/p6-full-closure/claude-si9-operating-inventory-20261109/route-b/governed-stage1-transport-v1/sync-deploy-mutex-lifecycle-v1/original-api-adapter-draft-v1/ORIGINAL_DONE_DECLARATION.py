@dataclass(frozen=True, slots=True)
class Done:
    """The outcome of one child process: the exit code and the raw bytes of both streams."""

    code: int
    out: bytes = b""
    err: bytes = b""

    @property
    def ok(self) -> bool:
        """True when the process exited with status 0."""
        return self.code == 0

    def text(self) -> str:
        """Standard output as text (UTF-8; undecodable bytes kept as surrogates)."""
        return self.out.decode("utf-8", "surrogateescape")

    def detail(self) -> str:
        """The last non-empty line of the error (or output) stream, scrubbed, for a report."""
        for stream in (self.err, self.out):
            lines = [line.strip() for line in stream.decode("utf-8", "replace").splitlines()]
            lines = [line for line in lines if line]
            if lines:
                return scrub(lines[-1])[:DETAIL_CHARS]
        return f"exit status {self.code}"
