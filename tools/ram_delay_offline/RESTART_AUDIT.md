# RamPilot delay history across restarts | December 18, 2026

## Field evidence

The two point measurements of 273 and 363 ms conceal a gradual change across several builds. Read 75 private first/last available qlog segments covering 39 routes. For 37 routes segment zero was available. In all 37, the first valid published delay matched the saved LiveDelay estimate to 0.01 ms. The last valid sample in each opening segment showed 50 valid blocks and zero reported spread at that precision. This does not imply 50 independent measurements from the new trip.

For 35 pairs with consecutive hexadecimal route numbers and a segment-zero successor, the previous final available estimate matched the successor's first published delay. The sum of successor first published minus predecessor last published values was +15.70 ms (13 positive, 7 negative, 15 unchanged). This is a descriptive subtotal across observed boundaries. Missing routes, within-drive changes and sampling gaps prevent attributing the full observed difference to restarts.

| Route suffix | Reported build | Last sampled published ms | Last sampled estimate ms |
|---|---|---:|---:|
| 433 | 8c0f838f | 290.29 | 291.46 |
| 438 | 8c0f838f | 305.40 | 308.03 |
| 43f | 6e514bbb | 317.92 | 319.19 |
| 444 | 6e514bbb | 331.72 | 333.33 |
| 454 | cce066c1 | 347.66 | 349.18 |
| 456 | ca301633 | 352.97 | 350.92 |
| 457 | 99fe3234 | 350.92 | 350.92 |
| 459 | 99fe3234 | 356.51 | 359.59 |
| 45b | 99fe3234 | 364.58 | 366.12 |
| 45d | 99fe3234 | 365.67 | 367.15 |

Route 433 had 273.40 ms in segment 195. Route 45d showed 362.67 ms in segment 31. See [prior replay](README.md). No inference about actual motor latency or driver comfort follows from delay alone.

## Mechanism and candidate

[December 7 lagd source](https://github.com/wholesalebridgeowner/sunnypilot/blob/8c0f838f3724bed2a161d0a9585658afe2837b63/selfdrive/locationd/lagd.py) publishes a completed-block mean but saves an estimate including the current block even when only partly filled. With a full ring this gives the partial mean one of 50 equal votes. Restore fills every slot with that scalar and reinstates the count. This discards dispersion and loses the update count within the active block. It can shift in either direction. The source checks model fingerprint and invalid status. Exact installed local edits remain unavailable.

[history.py](history.py) is a separate offline implementation of just the history component. Retain the 49 completed means used by the original saturated ring plus one in-progress mean and count. Keep the partial block out of the reported completed mean until all 100 accepted updates arrive. Reject legacy scalar snapshots and mismatched contexts. Caller must supply versioned vehicle and estimator context. There is no device integration, transfer of old saved scalars, change to acceptance gates or override of steering commands.

## Verification

Run in this directory with Python 3 and numpy. Use the trusted pinned source only, as the comparison executes its BlockAverage class.

```sh
python -m unittest -v test_history
git show 8c0f838f3724bed2a161d0a9585658afe2837b63:selfdrive/locationd/lagd.py > /tmp/ram_reference_lagd.py
python compare_restart.py /tmp/ram_reference_lagd.py
```

Five tests passed. The comparison starts with 5,000 accepted updates in alternating 280/320 ms blocks. Then 20 simulated trips each provide 10 accepted updates at 500 ms and save at the boundary. The synthetic input deliberately stresses frequent restarts. It is not fitted to the truck. Legacy scalar restore ended at 366.206 ms with zero spread. Continuous processing and the candidate both ended at 307.755 ms with 44.229 ms spread. Candidate mean and available spread matched the uninterrupted reference after each update. This test does not reproduce route eligibility, cache cadence or the physical response of the truck.

For private endpoint review use the dependencies and schema from README.md and run `python endpoints.py /private/log.capnp /private/qlogs/*.zst` with anonymized filenames like 433_191.zst. Each row contains the segment name and build, cached and saved delay, sample count, first and last published delay, final estimate, standard deviation, block count and status. All delay values use milliseconds. Do not commit raw logs.

## Next validation

Instrument actual accepted lag updates, gate rejections and cache writes in offline replay. Compare identical accepted streams with and without restart boundaries, including actual cache cadence, operating conditions, software changes and stale or corrupted state. Verify behavior on held-out drives and inspect measured yaw, acceleration, lane clearance and steering peaks. Keep this separate from the vehicle until startup fallback, storage integrity, compatibility, full learner behavior and closed-loop safety are validated.
