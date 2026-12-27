#!/usr/bin/env python3
"""Compare two local snapshots of lab_tx and standard wl counters."""
import re
import sys
from pathlib import Path

FIELDS = ("tx32_fast", "tx64_raw", "tx64_fast", "txnobuf", "txerror",
          "txframe", "txretrans", "reset")


def parse(text):
    values = {}
    for key in FIELDS:
        matches = re.findall(r"(?m)\b" + key + r"(?:=|[ \t]+)(\d+)\b", text)
        if len(matches) != 1:
            raise ValueError(f"Expected one value for {key}")
        values[key] = int(matches[0])
    return values


def compare(before, after):
    delta = {key: after[key] - before[key] for key in FIELDS}
    if delta["reset"] or min(delta.values()) < 0:
        raise ValueError("Counter decreased or reset changed. Collect a fresh pair.")
    return delta


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: python3 compare.py before.txt after.txt")
    try:
        for field, change in compare(*(parse(Path(name).read_text(encoding="utf-8"))
                                       for name in sys.argv[1:])).items():
            print(f"{field} {change:+d}")
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
