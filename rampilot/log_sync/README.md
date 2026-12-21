# Ram full telemetry retention and parked sync

## Scope and rollout

The Railway production function comma-log-sync uses index.ts. Its five-minute polling schedule is unchanged. The truck needs the three Python runtime files from this change together. Review against the current local checkout before integrating, especially any unpushed edits. This branch does not install itself or change steering. Deploying Railway alone cannot extend device retention.

## Device

At normal space reclamation, after the segment lock check, link only rlog.zst to a private sibling directory named .ram-rlogs on the same filesystem. Link creation does not duplicate the data blocks. Normal deletion or external rotation continues, including all video. In addition to live segments the archive keeps up to seven days by original file mtime or 6 GiB by allocated size, whichever comes first. Cleanup runs on retention and every ten minutes while the deleter runs. The original 5 GiB and 10 percent free-space thresholds remain. The archive trades some rolling video history for longer telemetry history. At 8.87 MB per minute, 6 GiB is about 12 hours of driving. Actual capacity varies.

If linking fails, log the failure and prioritize normal reclamation. Check hard-link support on the actual data volume. Athena presents retained files at their original relative names and checks internal and external storage first. No video is added to the archive. Wi-Fi-only rlog jobs also check for a fresh, valid, offroad, unmetered device state before transfer and during progress callbacks. Keep the existing driving cancellation. Full telemetry can contain location and other sensitive data.

## Railway

Scan all returned trips in a seven-day window. The first poll that confirms parking checks the device inventory, prefers the most recent trip and its oldest surviving full logs, and refreshes the parked state before submission. The outstanding queue budget is eight including existing jobs. Do not enable cellular uploads. No deferred two-day RPC. Only positively identified queue entries start a 15-minute retry cooldown. Legacy lastRequested values are historical attempts only. An absent or rejected file is not counted as enqueued.

Status fields in status/latest.json

- checkedRoutes and routeErrors cover discovery work. missingFull counts segments without a known full file in the bucket or Comma cloud. unavailable is meaningful only after a successful parked inventory. Per-route manifests list absentOnDevice when checked.
- requested means accepted into Athena's queue. rejected and unconfirmed remain separate. Neither acceptance nor a Comma cloud link proves a Railway write.
- rlogsStored counts successful full-log bucket writes during this pass. uploaded includes reduced logs too. existing counts matching nonempty objects. missing counts failed mirror attempts. pendingMirror counts work deferred by the 12-file mirror budget. Full logs take the first ten slots when available. Two slots remain available for recent reduced logs.
- Driving or unknown state suppresses new device requests. Cloud-to-bucket mirroring can continue. A failed inventory leaves requests disabled for that pass.

## Validation

From repository root run `python -m unittest rampilot.log_sync.test_retention` and `node rampilot/log_sync/test.mjs` with Node 24. The tests use temporary files, selected real function bodies with simulated hardware and mocked network calls. No credentials required.

On the parked truck, verify a naturally rotated segment survives under its original virtual path, compare its size and digest after Railway transfer, and check the next startup suppresses transfers. Do not induce low space on the vehicle. Watch for archive errors and review disk use. Reverting the Python integration stops archive discovery and pruning. Existing retained files then remain on disk until separately managed. Revert Railway independently using its previous deployment if needed.

## Claude and Codex follow-up

Use paired end-of-drive and next-start full logs. Verify the reported reset of stiffness to 1.0 versus prior 1.05–1.47, checking persisted values, estimator validity, initialization order and actual controller inputs. Compare early and settled highway intervals to Dec 7 at matched speed and road. Check whether lane-center sway is supported by gyro and acceleration after accounting for road curvature and sensor bias. Treat reported Dec 18 and Dec 20 sway ratios, weaker tracking and settling times as hypotheses until reproduced. Keep this logging change independent from steering experiments.
