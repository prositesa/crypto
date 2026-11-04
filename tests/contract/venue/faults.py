"""Closed deterministic E6 fault schedule; no random, host clock or network."""

from dataclasses import dataclass
from enum import StrEnum


class FaultKind(StrEnum):
    DROP_RESPONSE = "DROP_RESPONSE"
    HTTP_503_UNKNOWN = "HTTP_503_UNKNOWN"
    HTTP_408 = "HTTP_408"
    ERROR_1006 = "ERROR_1006"
    ERROR_1007 = "ERROR_1007"
    REFUSE_503 = "REFUSE_503"
    REFUSE_1008 = "REFUSE_1008"
    REFUSE_1001 = "REFUSE_1001"
    CONNECT_FAIL = "CONNECT_FAIL"
    QUERY_LAG = "QUERY_LAG"
    STREAM_DROP = "STREAM_DROP"
    STREAM_DUP = "STREAM_DUP"
    STREAM_REORDER = "STREAM_REORDER"
    STREAM_DELAY = "STREAM_DELAY"
    LISTENKEY_EXPIRE = "LISTENKEY_EXPIRE"
    DISCONNECT_24H = "DISCONNECT_24H"
    ALGO_REJECT = "ALGO_REJECT"
    CLOCK_SKEW = "CLOCK_SKEW"
    RATE_429 = "RATE_429"
    BAN_418 = "BAN_418"
    SYMBOL_RESTRICT = "SYMBOL_RESTRICT"
    PERMISSION_FLIP = "PERMISSION_FLIP"
    # mv-design MV11: the FakeBybit and FakeOKX faults beside FakeBinance's.
    KEY_EXPIRE = "KEY_EXPIRE"
    KEY_INACTIVITY_EXPIRE = "KEY_INACTIVITY_EXPIRE"
    REGION_RESTRICT = "REGION_RESTRICT"
    ACCOUNT_MODE_FLIP = "ACCOUNT_MODE_FLIP"
    PASSPHRASE_WRONG = "PASSPHRASE_WRONG"
    MAINTENANCE = "MAINTENANCE"


@dataclass(frozen=True, slots=True)
class Fault:
    kind: FaultKind
    path: str | None = None
    method: str | None = None
    value: int = 0

    def __post_init__(self) -> None:
        if type(self.kind) is not FaultKind or type(self.value) is not int:
            raise ValueError("native closed synthetic fault required")
        if self.path is not None and (type(self.path) is not str or not self.path.startswith("/")):
            raise ValueError("closed synthetic fault path required")
        if self.method is not None and self.method not in {"GET", "POST", "PUT", "DELETE"}:
            raise ValueError("closed synthetic fault method required")


class FaultSchedule:
    def __init__(self) -> None:
        self.pending: list[Fault] = []

    def append(self, fault: Fault) -> None:
        if type(fault) is not Fault:
            raise TypeError("native Fault required")
        fault.__post_init__()
        self.pending.append(fault)

    def take(self, method: str, path: str) -> Fault | None:
        stream = {
            FaultKind.STREAM_DROP,
            FaultKind.STREAM_DUP,
            FaultKind.STREAM_REORDER,
            FaultKind.STREAM_DELAY,
            FaultKind.LISTENKEY_EXPIRE,
            FaultKind.DISCONNECT_24H,
        }
        for index, fault in enumerate(self.pending):
            if fault.kind in stream and method != "STREAM":
                continue
            if fault.kind is FaultKind.ALGO_REJECT and method != "TRIGGER":
                continue
            if (fault.path is None or fault.path == path) and (
                fault.method is None or fault.method == method
            ):
                return self.pending.pop(index)
        return None


class WireFaultError(RuntimeError):
    def __init__(self, phase: str, reason: str) -> None:
        if phase not in {"CONNECT", "WRITE", "READ"}:
            raise ValueError("closed wire phase required")
        self.phase, self.reason = phase, reason
        super().__init__("SYNTHETIC_" + phase + "_" + reason)
