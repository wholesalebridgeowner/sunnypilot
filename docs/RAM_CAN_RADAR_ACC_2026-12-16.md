# Ram 1500 rear radar and lane-change braking review

December 16, 2026 • Offline review of a 2021 Ram 1500 • Documentation only

## What the recordings establish

The blind-spot message carried left and right occupancy. No rear range or closing speed was identified in the sample. During sampled cruising, factory ACC was enabled with openpilot longitudinal control inactive. The logs do not establish which vehicle factory ACC selected or why it braked during any particular pass.

| Recorded build | Full segments | Reduced segments | Bus 0 BSM_1 frames in full logs |
| --- | ---: | ---: | ---: |
| cce066c15afb | 2 | 0 | 250 |
| ca3016336f13 | 2 | 0 | 247 |
| 99fe323466b0 | 2 | 4 | 244 |
| Total | 6 | 4 | 741 |

The latest evening drive contributed reduced logs only. Its full CAN data was unavailable at review time. These samples do not establish what happened during the reported fast approach.

## Rear traffic

Decoded the recordings using the sunnypilot cereal schema and Ram DT signal definitions from the rampilot-learned-factor branch. The sampled builds were not all matched to their exact schema revisions. Counted bus 0 address 720 (0x2D0) only, excluding forwarded copies. Across 741 six-byte frames only the left and right warning bits changed. All four combinations appeared.

A preliminary screen of 131 other bus/address pairs across four cruising segments compared individual bit frequencies during active and inactive warnings using the preceding BSM sample. Two IDs (0x332 and 0x3AF on bus 0) exceeded a 0.55 absolute frequency difference for at least one bit against left occupancy. Neither was validated as a rear track. The screen is vulnerable to coincidental correlations and can miss continuous or multiplexed signals. It cannot rule out other messages or a separate network. Factory warning logic may use information that Comma never receives.

## Forward perception and braking

All sampled CarParams records reported enableBsm true, radarUnavailable true and openpilotLongitudinalControl false. No sampled carControl record showed longActive true, including windows with cruise enabled. Full logs contained camera model lane lines and lead predictions. Valid radarState leads in the sample were tagged as vision, and no liveTracks points were observed. This describes Comma's inputs. It does not establish the capabilities of the factory radar.

Lane geometry and lead predictions alone do not demonstrate reliable target-lane vehicle assignment. Whether factory ACC receives or acts on lane-change intent remains unresolved.

## Follow-up for offline review

- Validate candidate signals across independent left and right approaches with synchronized evidence of relative position and speed. Include negative controls and check data age and dropouts.
- For reported braking, align turn signal, lane-change phase, lane geometry, lead estimates, factory cruise state, pedal input and measured deceleration. Compare an intended pass with a completed pass and a canceled maneuver. Record uncertainty where the factory target cannot be observed.
- Lane-change intent alone does not establish that the current lead is clear. Preserve collision protection. No control changes or deployment are proposed here.
