# RAM Pilot — cross-session handoff, November 30, 2026

The documents and offline diagnostic code below are committed in this repository, not in openpilot-ram1500. Fetch the research branch to read them; do not merge or deploy it to the vehicle.

- [Autonomous passing research](RAM_AUTONOMOUS_PASSING_RESEARCH_HANDOFF_2026-11-30.md) — development branch, commit `2a895c815a8b36bf2196dc52859fe7be9d5c5b9d`.
- [Offline rear radar / CAN inventory tool](https://github.com/wholesalebridgeowner/sunnypilot/blob/research/ram-rear-radar-offline/tools/ram_rear_radar_audit.py) — research branch, commit `c6399ff74d3c37b424558effa6ac884720e325b7`. Not validated against actual logs yet.
- [Interstate lane-change incident](https://github.com/wholesalebridgeowner/sunnypilot/blob/research/ram-rear-radar-offline/docs/RAM_LANE_CHANGE_INCIDENT_2026-11-30.md) — 13:20 Central / 19:20 UTC, clarification commit `e6a5322fbd082fd6bc0578b45bac0ce8b8bbc1f9`.
- [Unexpected Comma restart / loss of assistance](https://github.com/wholesalebridgeowner/sunnypilot/blob/research/ram-rear-radar-offline/docs/RAM_UNEXPECTED_RESTART_INCIDENT_2026-11-30.md) — 13:40 Central / 19:40 UTC, commit `1998c94f04f1bd2a2fc6682a2b4c9c1afe22a948`.

Owner reports truck back near a Pi around 16:35 Central. Prioritize read-only preservation and offline review of original logs for both incidents; root causes are unconfirmed. Railway sync reported transfers but the incident segments have not been decoded. No live control changes, deployment, or public-road reproduction. Keep assistance disengaged pending qualified safety review. This is a documentation-only handoff.
