"""RamPilot longitudinal control for the Ram 1500 DT: the comma can only add braking.

The factory cruise module (DASM, camera side, bus 2) keeps running and computing its own DAS_3 at 50 Hz. With openpilot
longitudinal on, the comma re-sends every factory DAS_3 on bus 0, built from that frame (COUNTER included, checksum
recomputed):

- unchanged (byte for byte) unless openpilot longitudinal is active, the factory cruise is active, and the comma
  adds braking (with hysteresis) or holds a stop it made;
- unchanged whenever the factory frame itself requests braking or brake preparation (ACC_DECEL_REQ, COLLISION_BRK_PREP
  or ACC_BRK_PREP): the Panda never blocks such a frame, it goes straight to the truck, and the comma's copy is refused;
- when it adds braking: ACC_DECEL_REQ is set, ACC_DECEL is the comma's request (limited to ACCEL_MIN),
  ENGINE_TORQUE_REQUEST is at most 0 Nm and ENGINE_TORQUE_REQUEST_MAX is cleared;
- nothing else is ever changed: ACC_ACTIVE, ACC_AVAILABLE, ACC_FAULTED, COLLISION_BRK_PREP, ACC_BRK_PREP, GR_MAX_REQ,
  DISABLE_FUEL_SHUTOFF, ACC_STANDSTILL and ACC_GO stay the factory's.

So the comma never removes factory braking and never asks for more engine torque than the factory. The Panda's
RamPilot long safety mode (safety param ChryslerSafetyFlags.RAMPILOT_LONG) checks each comma DAS_3 against the latest
factory frames. Design notes: LONG-DESIGN.md (kept with the RamPilot project notes, outside this repository).

Hysteresis: braking starts at accel <= START_BELOW and at least START_MARGIN below the factory's request; once started
it continues while accel < KEEP_BELOW and below the factory's request.

Hold: factory cruise still wants its set speed, so releasing the comma's braking at a standstill would let the factory
drive off by itself. When the comma's added braking was active as the truck came to a stop, the comma keeps braking
(HOLD_ACCEL, torque cut) whatever the planner asks, until the driver confirms with the resume or accel button or the
gas pedal. Leaving long control or factory cruise ends it at once. A stop the factory made on its own is never held.
Frames with factory braking pass through without ending a hold or the braking state; both resume on the next frame
without factory braking.

Gas pedal: the Panda refuses added braking while the gas is pressed, so a frame with the gas pressed is passed through
and resets the state, as if long control were not active.

Several factory frames in one update: the last COPIES_PER_UPDATE are answered, oldest first (the Panda accepts a copy of
the latest or the previous factory frame), each built from its own frame, with the state carried from one to the next.
"""
from collections import deque
from dataclasses import dataclass

# Strongest deceleration the comma asks for. It packs to ACC_DECEL raw 2559 (-3.4998 m/s^2), inside commaai/panda #1719's
# min_accel (raw 2558, -3.5042 m/s^2).
ACCEL_MIN = -3.5  # m/s^2

# ENGINE_TORQUE_REQUEST with no engine torque requested (raw 2000).
TORQUE_INACTIVE = 0.  # Nm

# Factory ACC_DECEL_REQ value while the DASM requests braking: 1 was the only nonzero value in 1,656,260 factory DAS_3
# frames (Codex item 23, factory-acc-23/observed.json: 0 x 1,627,603, 1 x 28,657).
# TODO: Codex item 56 verifies the value across all recorded drives.
DECEL_REQ_ACTIVE = 1

# Hysteresis (m/s^2)
START_BELOW = -0.25  # start adding braking at or below this request...
START_MARGIN = 0.25  # ...that is also at least this far below the factory's request
KEEP_BELOW = -0.05  # keep adding braking while the request is below this and below the factory's request

# Hold after a comma stop
STOPPED_SPEED = 0.3  # m/s, below this (or CarState standstill) the truck counts as stopped
HOLD_ACCEL = -2.0  # m/s^2, the interface's stopAccel

# Factory emergency frame, the Panda's test exactly: COLLISION_BRK_PREP or ACC_BRK_PREP set, or a decel request stronger
# than -2.5 m/s^2 (ACC_DECEL below raw 2764). After each one the Panda passes factory frames straight to the truck for
# 2 s and refuses the comma's copies; the factory shows its own forward collision warning.
EMERGENCY_DECEL_RAW = 2764
EMERGENCY_DECEL = EMERGENCY_DECEL_RAW * 0.004885 - 16.  # -2.49786 m/s^2, raw 2764 exactly as the parser computes it


def is_emergency(das_3: dict[str, float]) -> bool:
  # raw < 2764 <=> parsed ACC_DECEL < EMERGENCY_DECEL: the parser's value for raw 2764 is the same float
  return (das_3["COLLISION_BRK_PREP"] != 0 or das_3["ACC_BRK_PREP"] != 0 or
          (das_3["ACC_DECEL_REQ"] != 0 and das_3["ACC_DECEL"] < EMERGENCY_DECEL))


# Signals the comma may change. Every other field is always copied from the factory frame.
CHANGEABLE = ("ACC_DECEL_REQ", "ACC_DECEL", "ENGINE_TORQUE_REQUEST", "ENGINE_TORQUE_REQUEST_MAX")


@dataclass(frozen=True)
class StandstillInputs:
  stopped: bool = False  # CarState standstill or vEgo < STOPPED_SPEED
  confirm: bool = False  # since the last decision: a resume/accel button press (not a release) or a new gas press
  gas_pressed: bool = False  # CarState gasPressed now


@dataclass(frozen=True)
class LongState:
  braking: bool = False  # adding braking (hysteresis)
  hold: bool = False  # holding a stop the comma made, until the driver confirms
  # stopped at the last decision. True after a reset, so starting already stopped never counts as the comma's stop.
  stopped: bool = True


def factory_brakes(das_3: dict[str, float]) -> bool:
  """The factory frame requests braking or brake preparation: the Panda never blocks it."""
  return das_3["ACC_DECEL_REQ"] != 0 or das_3["COLLISION_BRK_PREP"] != 0 or das_3["ACC_BRK_PREP"] != 0


def factory_brakes_raw(dat: bytes) -> bool:
  """factory_brakes() from the frame bytes: ACC_DECEL_REQ in byte 4 bits 4-6, the two brake-prep bits in byte 6 bits 0-1
  (the Panda's own test)."""
  return ((dat[4] >> 4) & 0x7) != 0 or (dat[6] & 0x03) != 0


def factory_accel(das_3: dict[str, float]) -> float:
  """The factory's implied acceleration request in m/s^2: its ACC_DECEL while it requests braking, otherwise 0
  (no braking requested; any engine torque request is not expressed in m/s^2)."""
  return das_3["ACC_DECEL"] if das_3["ACC_DECEL_REQ"] != 0 else 0.


def _braking(das_3: dict[str, float], decel: float) -> dict[str, float]:
  factory_braking = das_3["ACC_DECEL_REQ"] != 0
  if factory_braking:
    decel = min(decel, das_3["ACC_DECEL"])  # never weaker than the factory's own active deceleration
  return {
    "ACC_DECEL_REQ": das_3["ACC_DECEL_REQ"] if factory_braking else DECEL_REQ_ACTIVE,
    "ACC_DECEL": decel,
    "ENGINE_TORQUE_REQUEST": min(das_3["ENGINE_TORQUE_REQUEST"], TORQUE_INACTIVE),
    "ENGINE_TORQUE_REQUEST_MAX": min(das_3["ENGINE_TORQUE_REQUEST_MAX"], 0),
  }


def das_3_overrides(das_3: dict[str, float], long_active: bool, accel: float, state: LongState,
                    inputs: StandstillInputs) -> tuple[dict[str, float], LongState]:
  """Signals to change in the factory DAS_3 `das_3` (parsed values), and the next state. An empty dict passes the
  factory frame through. `accel` is openpilot's requested acceleration (CarControl.actuators.accel)."""
  # Braking is added only inside an active factory cruise session: the frame's ACC_ACTIVE is never changed, and a
  # brake request in a frame that says ACC is off is not a combination the factory sends. Leaving either ends any
  # braking and hold at once. The gas pedal does the same: the Panda refuses added braking while it is pressed.
  if not long_active or inputs.gas_pressed or das_3["ACC_ACTIVE"] != 1:
    return {}, LongState()

  factory = factory_accel(das_3)
  hold, braking = state.hold, state.braking
  # Only a confirm that came after the hold started releases it: the caller passes fresh presses (a resume/accel button
  # press, or the start of a gas press) since its last decision, and a confirm in the decision that starts the hold is
  # from before the stop and is dropped.
  if hold and inputs.confirm:
    hold = braking = False  # the driver confirmed: braking only if the planner asks past the start threshold

  if factory_brakes(das_3):
    # The Panda forwards every factory frame that requests braking or brake prep to the truck and refuses a copy of
    # it, so the comma adds nothing here. The braking state carries over unchanged (no needless restart of the
    # hysteresis when the factory lets go), a hold survives and resumes on the next frame without factory braking, and
    # a stop during factory braking is the factory's own: it starts no hold.
    return {}, LongState(braking=braking, hold=hold, stopped=inputs.stopped)

  # comparisons are false for NaN: never starts, and stops
  if braking:
    braking = accel < KEEP_BELOW and accel < factory
  else:
    braking = accel <= START_BELOW and accel <= factory - START_MARGIN

  # the comma's braking was active as the truck came to a stop: hold it there
  if not hold and inputs.stopped and not state.stopped and (state.braking or braking):
    hold = True

  if hold:
    overrides = _braking(das_3, HOLD_ACCEL)
  elif braking:
    overrides = _braking(das_3, max(accel, ACCEL_MIN))
  else:
    overrides = {}
  return overrides, LongState(braking=braking, hold=hold, stopped=inputs.stopped)


# Factory COUNTER order. The comma sends a copy only when the factory counter moved forward from its last copy, so it
# never repeats a counter or goes back to an older one. After a gap with no copy, any counter starts a new sequence.
COUNTER_FORWARD_MAX = 7  # a step of 1..7 is forward; 0 and 8..15 are a repeat or an older frame
COUNTER_RESYNC_FRAMES = 10  # 100 ms of controller frames without a copy
COPIES_PER_UPDATE = 2  # factory frames answered per update: the latest and the previous; older ones are skipped


def counter_moves_forward(counter: int, last_counter: int | None, frames_since_last: int) -> bool:
  if last_counter is None or frames_since_last > COUNTER_RESYNC_FRAMES:
    return True
  return 1 <= (counter - last_counter) % 16 <= COUNTER_FORWARD_MAX


# What reached bus 0. The Panda reports every frame it transmits on bus 0 back to the host as src 128 (a returned
# frame): the factory DAS_3 it forwarded, or the comma copy it accepted. A copy it refused comes back as src 192 instead.
# The comma three's F4 Panda makes the echo only when the CAN controller reports the frame sent (bxcan.h: mailbox 0
# transmit OK, which needs another module on the bus to acknowledge it), so a frame lost before that, for example in a
# CAN reset, does not echo. An accepted copy can also never come back at all: the Panda removes waiting DAS_3 copies
# when a factory brake frame goes ahead of its bus 0 queue, and drops one its full queue cannot take
# (rampilot/panda-patches/0002).
DAS_3_ECHO_SRC = 128  # bus 0 + 128
DAS_3_REJECT_SRC = 192  # bus 0 + 192: a copy the Panda refused
NOT_DELIVERED_WINDOW_NS = 500_000_000  # recent added-braking copies replaced by the factory frame


def das_3_counter(dat: bytes) -> int:
  return dat[6] >> 4


# factory DAS_3 frames (20 ms apart) arriving with no bus-0 DAS_3 echo between them: the Panda's 60 ms delivery timeout
DELIVERY_GAP_FRAMES = 3


class Das3Delivery:
  """Per factory DAS_3 counter: the factory frame (bus 2), the comma's copy (from the controller) and the bus-0 echoes.

  A counter is judged once the comma's copy and an echo are both known (in either order): when the copy added braking
  and the truck got the factory frame instead, that is a frame of added braking not delivered, unless the factory frame
  requests braking or brake prep (the Panda forwards those by design). A copy that never comes back is judged when the
  echo of a later frame arrives (the Panda sends in order): one sent before that frame reached the host, which neither
  echoed nor came back refused, never reached bus 0, and with added braking (and a factory frame without braking or brake
  prep) it is a frame of added braking not delivered. Such copies are counted once the update's frames are all seen
  (tick), so a refusal later in the same batch still clears one. Order is the order of arrival and sending here, not the
  4-bit COUNTER, and an echo is matched to a frame by its bytes, so echoes that are many frames late count nothing
  (unless the bytes repeat a newer frame's exactly). The comma three's F4 Panda reports an echo once the frame is sent,
  after the frame itself reached the host; the comma four's H7 Panda, on an idle bus, reports a forwarded frame's echo
  before the frame itself, and such an echo counts for that frame too."""

  def __init__(self):
    self.factory: dict[int, bytes] = {}
    # counter -> (copy, added braking, sequence number when sent, the factory frame it copied)
    self.sent: dict[int, tuple[bytes, bool, int, bytes | None]] = {}
    # copies still unjudged when their counter came round again (16 frames later), until a later echo judges them
    self.unjudged: deque[tuple[bytes, bool, int, bytes | None]] = deque(maxlen=32)
    self.factory_seq: dict[int, int] = {}  # counter -> sequence number when the factory frame arrived
    self.seq = 0  # factory frames received and copies sent, in order
    # (counter, bytes, sequence number then) of the latest echo whose counter was not the latest factory frame's: on an
    # idle bus, the echo of a frame about to arrive
    self.last_echo: tuple[int, bytes, int] | None = None
    self.last_factory_counter: int | None = None
    # copies passed over by an echo in this update, with its time, counted at the next tick unless refused before then
    self.passed: list[tuple[tuple[bytes, bool, int, bytes | None], int]] = []
    self.echoes: dict[int, list[bytes]] = {}
    self.first_ns: int | None = None
    self.now_ns: int | None = None
    self.last_echo_ns: int | None = None
    # factory frames received since the last bus-0 echo: the host is receiving, so a long echo age is not a host pause
    self.factory_since_echo = 0
    self.not_delivered: deque[int] = deque()  # times of added-braking copies replaced by the factory frame
    # The Panda's RamPilot long fallback counts a refused copy only while it holds the factory frame back (controls
    # allowed, the comma standing in): that factory frame never reaches bus 0. After any other controls drop it forwards
    # the factory frame and refuses the copy, which is harmless. A refusal is judged by whether its factory frame comes
    # back as a bus-0 echo before a later frame does.
    self.factory_echoed: dict[int, bytes] = {}  # counter -> the factory frame, once it came back as a bus-0 echo
    self.refusals_pending: deque[tuple[int, bytes, int, int]] = deque(maxlen=32)  # (counter, factory frame, its seq, time)
    self.refused: deque[int] = deque()  # times of refusals whose factory frame was held back
    # times the count of factory frames since the last bus-0 echo reached DELIVERY_GAP_FRAMES (the Panda's 60 ms delivery
    # timeout), seen frame by frame, also inside one update batch whose last frames reset it
    self.gaps: deque[int] = deque()

  def observe(self, stamp: int, dat: bytes, src: int) -> None:
    """A DAS_3 frame from the factory (src 2), a bus-0 echo (src 128) or a refused copy (src 192), in arrival order."""
    if len(dat) != 8:
      return
    counter = das_3_counter(dat)
    if src == 2:
      # a new factory frame for this counter: anything still held for it is from the previous counter cycle
      self.seq += 1
      self.factory[counter] = dat
      self.factory_seq[counter] = self.seq
      held = self.sent.pop(counter, None)
      if held is not None:
        self.unjudged.append(held)
      self.echoes.pop(counter, None)
      self.factory_echoed.pop(counter, None)
      self.factory_since_echo += 1
      if self.factory_since_echo == DELIVERY_GAP_FRAMES:
        self.gaps.append(stamp)
      # On an idle bus the Panda reports a forwarded frame's echo before the frame itself: when the last DAS_3 event was
      # the echo of exactly this frame (nothing arrived or was sent in between), that echo is this frame's.
      if self.last_echo == (counter, dat, self.seq - 1):
        self.echoes[counter] = [dat]
        self.factory_echoed[counter] = dat
        self._passed_over(self.seq, stamp)
      self.last_factory_counter = counter
    elif src == DAS_3_ECHO_SRC:
      self.last_echo_ns = stamp
      self.factory_since_echo = 0
      self.last_echo = (counter, dat, self.seq) if counter != self.last_factory_counter else None
      held = self.sent.get(counter)
      if held is not None and dat == held[0]:
        ref = held[2]  # the comma's copy now held for this counter
      elif dat == self.factory.get(counter):
        ref = self.factory_seq[counter]  # the factory frame now held for this counter
      else:
        # not a frame held for this counter now: a copy from an earlier counter cycle (an echo 16 or more frames late),
        # which reached bus 0, or a frame the host has not received yet (the idle-bus order above)
        late = [u for u in self.unjudged if u[0] == dat]
        self.unjudged = deque((u for u in self.unjudged if u[0] != dat), maxlen=self.unjudged.maxlen)
        if late:
          self._passed_over(late[-1][2], stamp)
        return
      self.echoes.setdefault(counter, []).append(dat)
      if dat == self.factory.get(counter):
        self.factory_echoed[counter] = dat
      self._judge_refusals(ref)
      self._judge(counter, stamp)
      self._passed_over(ref, stamp)
    elif src == DAS_3_REJECT_SRC:
      # refused: this copy was never on its way to the truck, and an echo in the same update does not count it
      factory = self.factory.get(counter)
      if factory is not None:  # judged by the next echo (_judge_refusals)
        self.refusals_pending.append((counter, factory, self.factory_seq[counter], stamp))
      if counter in self.sent and self.sent[counter][0] == dat:
        self.sent.pop(counter)
      self.passed = [(held, t) for held, t in self.passed if held[0] != dat]

  def tick(self, now_ns: int) -> None:
    if self.first_ns is None:
      self.first_ns = now_ns
    self.now_ns = now_ns
    self._count_passed()

  def copy_sent(self, dat: bytes, added_braking: bool) -> None:
    counter = das_3_counter(dat)
    self.seq += 1
    self.sent[counter] = (dat, added_braking, self.seq, self.factory.get(counter))
    if self.now_ns is not None:
      self._judge(counter, self.now_ns)

  def _judge(self, counter: int, stamp: int) -> None:
    if counter not in self.sent or not self.echoes.get(counter):
      return
    copy, added, _, _ = self.sent.pop(counter)
    echoes = self.echoes.pop(counter)
    factory = self.factory.get(counter)
    # a factory frame that requests braking or brake prep reaches the truck by design (the Panda never blocks it)
    if added and factory is not None and not factory_brakes_raw(factory) and \
       any(e == factory and e != copy for e in echoes):
      self.not_delivered.append(stamp)

  def _passed_over(self, ref: int, stamp: int) -> None:
    # copies sent before the echoed frame that neither echoed nor came back refused never reached bus 0
    passed = [self.sent.pop(c) for c in [c for c, held in self.sent.items() if held[2] < ref and not self.echoes.get(c)]]
    passed += [held for held in self.unjudged if held[2] < ref]
    self.unjudged = deque((held for held in self.unjudged if held[2] >= ref), maxlen=self.unjudged.maxlen)
    self.passed += [(held, stamp) for held in passed]

  def _count_passed(self) -> None:
    for (_, added, _, factory), stamp in self.passed:
      if added and factory is not None and not factory_brakes_raw(factory):
        self.not_delivered.append(stamp)
    self.passed = []

  def echo_age_ms(self) -> float:
    """ms since the last bus-0 DAS_3 echo (since monitoring started when there was none)."""
    if self.now_ns is None:
      return 0.
    since = self.last_echo_ns if self.last_echo_ns is not None else self.first_ns
    return max(self.now_ns - since, 0) / 1e6

  def _judge_refusals(self, ref: int) -> None:
    # an echo of the frame with sequence number ref: a pending refusal whose factory frame was echoed was harmless; one
    # whose factory frame is older than ref and still not echoed was held back by the Panda
    keep = deque(maxlen=self.refusals_pending.maxlen)
    for counter, factory, seq, stamp in self.refusals_pending:
      if self.factory_echoed.get(counter) == factory:
        continue
      if seq < ref:
        self.refused.append(stamp)
      else:
        keep.append((counter, factory, seq, stamp))
    self.refusals_pending = keep

  def gaps_recent(self) -> int:
    """Times in the last 0.5 s that DELIVERY_GAP_FRAMES factory frames arrived with no bus-0 DAS_3 echo between them:
    nothing reached the truck for the Panda's 60 ms delivery timeout."""
    if self.now_ns is not None:
      while self.gaps and self.now_ns - self.gaps[0] > NOT_DELIVERED_WINDOW_NS:
        self.gaps.popleft()
    return len(self.gaps)

  def refused_recent(self) -> int:
    """Copies the Panda refused while it held their factory frame back, in the last 0.5 s: the refusals its RamPilot long
    fallback counts (three in a row latch it), so selfdrived reads them as evidence that a controls drop is that fallback.
    Refusals after any other controls drop, when the factory frame is forwarded, do not count."""
    if self.now_ns is not None:
      while self.refused and self.now_ns - self.refused[0] > NOT_DELIVERED_WINDOW_NS:
        self.refused.popleft()
    return len(self.refused)

  def not_delivered_recent(self) -> int:
    """Frames in the last 0.5 s where the comma sent added braking but the truck got the factory frame, or nothing."""
    self._count_passed()
    if self.now_ns is not None:
      while self.not_delivered and self.now_ns - self.not_delivered[0] > NOT_DELIVERED_WINDOW_NS:
        self.not_delivered.popleft()
    return len(self.not_delivered)
