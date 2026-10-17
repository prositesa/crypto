"""Stand-in for the websockets package (the test image has no third-party packages); tests patch connect."""


class WebSocketException(Exception):
    """The base error of the real package."""


def connect(*args, **kwargs):
    raise OSError("websockets stub: a test must patch connect")
