# Shared Uconnect dashboard (comma four)

This optional service displays the RamPilot readings on the Magic Box browser. It is the comma three's dashboard carried to the comma four. The advisor supplies vehicle speed, the enabled cruise setpoint, lateral control activity, torque-controller saturation and lane-change phase. The four's Python screen supplies the current drive's heartbeat, the blind-spot feed configuration at startup, the screen's unit choice, the truck's speed-limit sign and the validated diesel readings. Both use their existing subscriptions. Dashboard clients share one cached sample.

## Same readings as the comma screen

The speed-limit sign and the diesel rows go through the four's own screen functions (`selfdrive/ui/sunnypilot/mici/onroad/ram_readouts.py`: `current_ram_message`, `sign_value`, `diesel_rows`). The screen producer includes the truck's readings only when the screen's rule draws them (fresh within 100 ms of the UI's receive clock, valid, current drive). The service converts them with the same functions. So the phone shows the same whole numbers, units, rows, row order, text and Unknown states as the comma screen. The diesel section is hidden whenever the screen hides its panel. With every validation switch off, as shipped, that is always: "Wait for exact". DPF regen stays **Unknown** until its switch is on and a fresh validated reading exists. Vehicle speed and the cruise setpoint come from the advisor and use the screen's unit choice. They are not drawn from the same fields as the screen's own speed.

Differences that remain:

- The phone follows the screen at the relay's pace: a change reaches the phone with the next packet, up to 0.5 s later, plus the browser's 0.5 s sampling.
- The comma screen gives the sign and the diesel panel's corner to the blind-spot warning, to reverse gear and to top-of-screen alerts. The phone keeps showing them.
- Without the advisor or the drive heartbeat the phone shows nothing at all, as on the comma three.

## Relay and stale data

The sources each send at most two nonblocking local datagrams per second to separate endpoints in an owner-only directory, `/dev/shm/rampilot-dash-<uid>`. Packets carry original event timestamps and a monotonic send time. Only current-drive values within their individual age limits enter the displayed sample. Loss of the drive heartbeat or vehicle speed clears the whole dashboard. Other missing inputs clear their own readings. A source packet expires after 1.25 seconds. The service checks at 2 Hz. The browser also clears a frozen connection and falls back to authenticated polling if needed.

The screen producer is `selfdrive/ui/sunnypilot/screen_dashboard.py`, called once per UI frame at the end of `UIStateSP.update()`, after the UI's `SubMaster` update and sunnypilot's own work. It reads `ui_state.sm` and adds no subscriber. Between sends it does one clock read and one comparison. Without the dashboard directory it does one `lstat` every 0.5 s and nothing else. It never creates the directory, never waits on a send and never raises into the UI loop.

The feed is isolated like the screen's own readouts. A missing receiver, a full queue or a replaced endpoint only drops that sample. Any unexpected failure turns the feed off until the screen restarts, closes its socket and logs once; the stock HUD, alerts and the comma screen's readouts keep drawing. If the feed module cannot even be imported, the screen starts without it. In the other direction, a failure in the comma screen's readout drawing hides the readouts on the comma only (RAMPILOT.md item 11); the phone feed reads the data, not the drawing, and keeps going. A failure in card's decoding blanks the readouts at the source, so both hide.

## Datagram format

Each datagram is one compact JSON object, at most 4096 bytes, sent to `<dir>/advisor.sock` or `<dir>/screen.sock`:

```json
{"v": 1, "source": "screen", "at_us": 61500000, "fields": {"deviceState": [61498000, true, 55000000]}}
```

- `v`: 1. `source`: `"advisor"` or `"screen"`, matching the endpoint.
- `at_us`: send time, CLOCK_MONOTONIC in microseconds (Python `time.monotonic_ns() // 1000`). openpilot's Python publishers stamp `logMonoTime` on the same clock.
- `fields`: one entry per message, each a list whose first element is that message's `logMonoTime` in microseconds. An entry is left out when the producer's own freshness rule fails.

Advisor entries (unchanged from the comma three):

| Entry | Contents |
| --- | --- |
| `carState` | `[stamp, vEgo m/s, cruise setpoint m/s or null]` |
| `carControl` | `[stamp, latActive]` |
| `controlsState` | `[stamp, torque-controller saturated]` |
| `drivingModelData` | `[stamp, laneChangeState name]` |

Screen entries:

| Entry | Contents | Producer rule |
| --- | --- | --- |
| `deviceState` | `[stamp, started, startedMonoTime µs]` | alive, valid, under 1.5 s |
| `carParams` | `[stamp, enableBsm]` | alive, valid, under 75 s |
| `carStateSP` | `[stamp, speed limit m/s or null, DPF regen bool or null, {values}]` | the screen's `current_ram_message` |
| `display` | `[at_us, metric]` | always (four only) |

`carStateSP` values are the validated US readings, each present only with its validity flag set and a finite, non-negative value: `fuel_us_gal`, `average_mpg`, `instant_mpg`, `idle_gph`, `range_mi`, `def_pct`. The speed limit is `ramHudSpeedLimit` when `ramHudSpeedLimitValid` is set and it is finite and positive. Regen is present only for the identified EcoDiesel with `dpfRegenValid` set.

The four's packets are the comma three's format with one added screen entry, `display`. The comma three's service ignores it. This service reads a screen packet without it as US units. Either advisor producer works with either service.

Service age limits on top of the producer's: each entry's stamp must fall within the current drive (`startedMonoTime`) and within its limit of the packet's `at_us`: deviceState 1.5 s, carParams 75 s, carState, carControl and controlsState 100 ms, drivingModelData 500 ms, carStateSP 200 ms. The carStateSP limit is the screen's 100 ms plus 100 ms for queue delivery, so it never hides a reading the screen still draws. A packet whose `at_us` is in the future, older than 1.25 s, or not newer than the last accepted one is ignored.

## Snapshot served to the browser

`/api/state` and the WebSocket send the same sample:

```json
{"stale": false, "units": "mph", "speed": 45, "set_speed": 50, "speed_limit": 45,
 "diesel": [["DPF regen", "Unknown"], ["DEF", "72 %"]],
 "steering_active": true, "steering_limited": false, "blindspot_available": true, "lane_change": "off"}
```

`speed_limit` and `diesel` are exactly `sign_value(...)` and `diesel_rows(...)` for the relayed reading. An empty `diesel` list hides the section. A stale sample has every reading null and `diesel` empty.

## Starting the service

The default install leaves the dashboard off. A separately approved setup needs the relay-enabled advisor with its installed launcher, and this branch's screen, whose producer stays silent until the service creates its directory. Once the vehicle is parked and offroad, run the foreground service from the approved checkout, as the same user as openpilot, with the comma's private Wi-Fi IPv4 address.

```sh
bash rampilot/dash/start.sh <comma-private-ip>
```

The script uses the device venv (`/usr/local/venv/bin`, or `RAMPILOT_VENV_BIN`) for aiohttp. The service checks the advisor installation before binding its sockets or creating pairing credentials. Its first start creates an owner-only token in `/data/ram-diag/dash/token`. Pair the browser while parked using `http://<comma-private-ip>:8765/#token=<token>`. The page clears the fragment and uses tab-scoped storage. Use a trusted private network. HTTP traffic, including pairing credentials, can be observed by peers with access to that traffic. Ctrl-C stops the service.

The server limits streams to four WebSocket clients. All clients share the same sampling and resource guards. The service stops after two successive ten-second windows over 15% of one CPU core or one anonymous RSS reading over 150 MiB. A missing producer or busy receiver can drop packets. Successful browser requests do not refresh the source timestamps.

## Offline checks

On Linux with aiohttp available, run the dashboard tests from the checkout root.

```sh
python3 -m unittest discover -s rampilot/dash -p 'test_*.py'
```

The screen producer and the screen-to-phone parity tests need cereal (pycapnp) and the opendbc tree.

```sh
python3 -m pytest rampilot/tests/test_screen_dashboard.py rampilot/tests/test_dash_parity.py
```

The parity tests also run against the native `SubMaster` when msgq's Python module is importable, and against the comma three's service when `RAMPILOT_THREE_DASH_SHARED` names its `rampilot/dash/shared.py`.
