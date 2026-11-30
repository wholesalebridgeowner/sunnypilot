# RAM Pilot — lane-change safety incident

- Reported time: 2026-11-30 approximately 14:20 Eastern (19:20 UTC).
- Owner report: very bad lane change; vehicle did not stop at the outside lane line. Direction, exact lane geometry, driver intervention and actual trajectory not yet verified.
- Treat as a safety-critical lateral-control incident. Advise manual steering and discontinue assisted lane changes pending qualified review. Do not reproduce on public roads.
- Railway sync completed 19:21:39 UTC with 12 files transferred, 8 upload requests and zero reported request errors. The current drive and incident segment have not been identified or decoded. The automated route review at 19:20:43 UTC found no new eligible routes.
- Offline investigation window: 19:18–19:23 UTC; preserve original logs and match timestamps before interpreting. Review recorded road-facing imagery if available, lane boundaries and model path, lane-change state transitions, steering command versus measured response, torque limits, driver override, and software revision. Distinguish perception error, maneuver termination error, and tracking error; do not assume any cause.
- The autonomous-passing research remains offline-only. No control changes, deployment, or on-road experiments authorized. Do not ask the driver for interaction while driving.

## Owner clarification — same incident

The lane change itself occurred, but the truck behaved as though it did not recognize the next lane over and did not stop at the outside lane line. The owner was traveling on an interstate, not in the previously reported bike-lane scenario. Exact markings, direction, lane geometry, intervention, and model output are still unverified. Destination-lane acquisition failure is a working hypothesis, not a confirmed diagnosis. Prioritize distinguishing an incorrect perceived/model path from failure to terminate the maneuver or lateral tracking overshoot using the recorded 14:20 Eastern (19:20 UTC) evidence. No public-road reproduction or control changes; retain the prior safety restrictions.
