from dataclasses import dataclass
from typing import Optional


@dataclass
class ProgressEvent:
    stage: str                      # metadata | download | natives | loader | java | launch
    message: str
    percent: float = -1.0           # -1 = indeterminate
    speed_bps: float = 0.0
    eta_s: Optional[float] = None
    bytes_done: int = 0
    bytes_total: int = 0


def fmt_speed(bps: float) -> str:
    return f"{bps / 1048576:.1f} MB/s" if bps >= 1048576 else f"{bps / 1024:.0f} KB/s"


def fmt_eta(s) -> str:
    if s is None:
        return ""
    s = int(s)
    return f"{s // 60}:{s % 60:02d}"
