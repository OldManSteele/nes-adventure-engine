"""The limits every harness run is checked against (task 4.2; R9.25, R49.8, R49.9; design 9.2).
lib.lua measures the main-loop cycles per frame, the peak hardware stack and the peak cc65 software stack in every run and prints
them as `measure_*` info keys when the script calls finish(). `check_measurements` turns those figures into failure messages.
"""
from __future__ import annotations

NMI_INTERVAL_CYCLES = 29780     # NTSC CPU cycles between two NMIs (design 3.4)
STACK_MARGIN = 16               # R49.9: a stack within 16 bytes of its allocated size fails
HW_STACK_SIZE = 64              # design 3.2: bytes of the stack page reserved for the hardware stack


def stack_sizes(symbols: dict[str, int], hw_stack_size: int = HW_STACK_SIZE) -> tuple[int, int | None]:
    """(hardware stack size, software stack size) in bytes. The software stack size is `__STACKSIZE__` of the ld65 configuration
    (it is in the label file); None when the label file has no such symbol, and then the software stack is not checked."""
    return hw_stack_size, symbols.get("__STACKSIZE__")


def _int(info: dict[str, str], key: str) -> int | None:
    return int(info[key]) if key in info else None


def _stack_failure(kind: str, info: dict[str, str], key: str, size: int | None) -> str | None:
    peak = _int(info, f"measure_{key}_stack_peak")
    if peak is None or size is None:
        return None
    margin = size - peak
    if margin > STACK_MARGIN:
        return None
    frame = info.get(f"measure_{key}_stack_peak_frame", "?")
    return (f"{kind} stack: peak use {peak} of {size} bytes leaves a margin of {margin} bytes; "
            f"at least {STACK_MARGIN + 1} bytes are required (first reached in frame {frame})")


def check_measurements(info: dict[str, str], *, hw_stack_size: int = HW_STACK_SIZE, soft_stack_size: int | None = None,
                       allow_lag: bool = False, allow_hw_stack: bool = False, allow_soft_stack: bool = False) -> list[str]:
    """Failure messages for the measurements of one run (empty: all inside the limits). `allow_*` switch one check off for a test
    that causes the condition on purpose; the figures are still measured and reported."""
    failures: list[str] = []
    frames = _int(info, "measure_frames")
    if frames is None:
        return failures                     # the script never reached finish(): nothing was reported
    if not allow_lag:
        lagged = _int(info, "measure_lag_frames") or 0
        if lagged:
            failures.append(f"frame lag: frame {info['measure_lag_first_frame']} did not finish before the next NMI "
                            f"({info['measure_lag_first_cycles']} cycles of main-loop logic, one NMI interval is "
                            f"{NMI_INTERVAL_CYCLES} cycles; lag flag set); {lagged} of {frames} measured frames lagged, "
                            f"the first is shown")
        over = _int(info, "measure_over_frames") or 0
        if over:
            failures.append(f"frame cycles: frame {info['measure_over_first_frame']} used {info['measure_over_first_cycles']} cycles, "
                            f"over the limit of {NMI_INTERVAL_CYCLES} (one NMI interval); {over} of {frames} measured frames "
                            f"were over, the first is shown")
    if not allow_hw_stack:
        message = _stack_failure("hardware", info, "hw", hw_stack_size)
        if message:
            failures.append(message)
    if not allow_soft_stack:
        message = _stack_failure("software", info, "soft", soft_stack_size)
        if message:
            failures.append(message)
    return failures
