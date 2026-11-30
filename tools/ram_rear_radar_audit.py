#!/usr/bin/env python3
"""Offline Ram blind-spot and receive-CAN inventory. Research only.

Run from an installed Sunnypilot checkout on a research computer:
  python -m openpilot.tools.ram_rear_radar_audit /path/to/rlog.zst

Local recorded logs only. No vehicle connection, transmission, control,
diagnostic requests, network upload, or automatic passing decisions.
"""
import argparse
import json
from collections import Counter
from pathlib import Path


def summarize(events):
  states = Counter()
  frames = {}
  params = []
  transitions = []
  previous = None
  total = Counter()
  first_ns = None
  for event in events:
    kind = event.which()
    total[kind] += 1
    t = int(event.logMonoTime)
    if first_ns is None:
      first_ns = t
    if kind == "carParams":
      cp = event.carParams
      params.append({
        "fingerprint": str(cp.carFingerprint),
        "enableBsm": getattr(cp, "enableBsm", None),
      })
    elif kind == "carState":
      cs = event.carState
      valid = bool(event.valid) and bool(getattr(cs, "canValid", False))
      if not valid:
        states["invalid"] += 1
        previous = None
        continue
      left = bool(cs.leftBlindspot)
      right = bool(cs.rightBlindspot)
      state = (left, right)
      states[f"left_{int(left)}_right_{int(right)}"] += 1
      if state != previous:
        transitions.append({
          "seconds": round((t - first_ns) / 1e9, 3),
          "left_reported": left, "right_reported": right,
          "initial_or_after_invalid": previous is None,
        })
      previous = state
    elif kind == "can":
      if not bool(event.valid):
        total["invalid_can_events"] += 1
        continue
      for frame in event.can:
        data = bytes(frame.dat)
        key = (int(frame.src), int(frame.address), len(data))
        row = frames.setdefault(key, {
          "count": 0, "payload_changes": 0, "last": None,
          "first_ns": t, "last_ns": t,
        })
        row["count"] += 1
        if row["last"] is not None and row["last"] != data:
          row["payload_changes"] += 1
        row["last"] = data
        row["last_ns"] = t

  inventory = []
  for (src, address, length), row in sorted(frames.items()):
    inventory.append({
      "source": src, "address_hex": hex(address), "bytes": length,
      "count": row["count"], "payload_changes": row["payload_changes"],
      "observed_span_seconds": round((row["last_ns"] - row["first_ns"]) / 1e9, 3),
    })
  return {
    "research_only": True,
    "interpretation": (
      "Blind-spot flags are reported warning states, not verified radar tracks. "
      "False flags do not establish a clear lane. Raw CAN identifiers and "
      "payload changes are unidentified until independently decoded and validated."
    ),
    "event_counts": dict(total),
    "car_params": params,
    "blindspot_state_counts": dict(states),
    "blindspot_transitions": transitions,
    "received_can_inventory": inventory,
    "raw_can_present": bool(inventory),
    "rear_object_range_or_velocity_verified": False,
  }


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("logs", nargs="+", type=Path, help="Local recorded rlog files")
  args = parser.parse_args()
  from openpilot.tools.lib.logreader import LogReader

  reports = []
  for path in args.logs:
    if not path.is_file():
      parser.error(f"Not a local regular file: {path}")
    # Each segment has its own monotonic origin and state history.
    reports.append({
      "file": path.name,
      "summary": summarize(LogReader(str(path.resolve()), sort_by_time=True)),
    })
  print(json.dumps(reports, indent=2, allow_nan=False))


if __name__ == "__main__":
  main()
