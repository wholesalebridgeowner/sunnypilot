"""The comma three's F4 Panda CAN path end to end on the PC: the real bxcan.h receive and transmit interrupts with the
RamPilot panda patches, the real can_common.h queues and the real Chrysler safety rule, on simulated bxCAN registers
(rampilot/tests/f4_bxcan_host.c).

  PANDA_BUILD=<firmware build dir with the patched panda/ and opendbc_repo/> python -m pytest rampilot/tests/test_f4_bxcan_host.py

The build dir is what panda-fw/tools/build_fw.sh makes. Without PANDA_BUILD every test is skipped with that reason,
unless REQUIRE_PANDA_BUILD=1, which makes that a failure.

The F4 Panda uses transmit mailbox 0 only: the first frame for an idle bus goes into the mailbox at once and stays there
until the bus takes it (sim_take_tx); later frames wait in the queue. The F4 reports a frame back to the host (an echo)
only once the bus took it with an acknowledgement (TXOK0).
"""
import os
import subprocess
import sys
import tempfile
import unittest

from cffi import FFI

BUILD = os.environ.get("PANDA_BUILD", "")
HERE = os.path.dirname(os.path.abspath(__file__))
SLOT = 72  # sizeof(CANPacket_t) in C: 70 packed bytes, aligned(4)
CHRYSLER = 9  # CarParams.SafetyModel.chrysler
RAM_DT, RAMPILOT_LONG = 1, 4  # ChryslerSafetyFlags
DAS_3 = 0x99
OTHER = 0x2A6
PERIOD = 20000  # us between factory DAS_3 frames
TORQUE_INACTIVE, ACC_DECEL_INACTIVE = 2000, 4094
QUEUE = 415  # waiting messages a 416-slot queue holds

ffi = FFI()
ffi.cdef("""
typedef struct {
  unsigned char fd : 1;
  unsigned char bus : 3;
  unsigned char data_len_code : 4;
  unsigned char rejected : 1;
  unsigned char returned : 1;
  unsigned char extended : 1;
  unsigned int addr : 29;
  unsigned char checksum;
  unsigned char data[64];
} CANPacket_t;
""", packed=True)
ffi.cdef("""
typedef struct {
  volatile uint32_t w_ptr;
  volatile uint32_t r_ptr;
  uint32_t fifo_size;
  CANPacket_t *elems;
} can_ring;
extern can_ring *rx_q;
extern can_ring *tx1_q;
extern uint32_t tx_buffer_overflow;
extern uint32_t safety_tx_blocked;
extern uint32_t sim_spi_resumes;
extern uint32_t sim_rx_release_errors;
extern uint32_t sim_tx_overwrites;
extern uint32_t sim_aborts;
bool sim_init(void);
void sim_error_irq(uint8_t can_number, uint32_t lec);
bool sim_rx(uint8_t can_number, uint32_t addr, bool extended, const uint8_t *data, uint8_t dlc);
bool sim_take_tx(uint8_t can_number, bool ok, uint32_t *addr, bool *extended, uint8_t *dlc, uint8_t *data);
bool sim_tx_pending_now(uint8_t can_number);
void sim_set_timer(uint32_t t);
int sim_das_3_bus0_counter(void);
bool sim_controls_allowed(void);
uint32_t sim_queue_len(uint8_t bus);
int set_safety_hooks(uint16_t mode, uint16_t param);
void can_rx(uint8_t can_number);
void process_can(uint8_t can_number);
void can_send(CANPacket_t *to_push, uint8_t bus_number, bool skip_tx_hook);
bool can_pop(can_ring *q, CANPacket_t *elem);
void can_set_checksum(CANPacket_t *packet);
""")


def build():
  out = tempfile.mkdtemp(prefix="f4host-")
  so = os.path.join(out, "f4_bxcan_host.so")
  panda = os.path.join(BUILD, "panda")
  cmd = ["gcc", "-shared", "-fPIC", "-nostdlib", "-fno-builtin", "-std=gnu11", "-Wfatal-errors", "-Wno-pointer-to-int-cast",
         f"-I{panda}/tests/libpanda", f"-I{panda}", f"-I{panda}/board", f"-I{os.path.join(BUILD, 'opendbc_repo')}",
         os.path.join(HERE, "f4_bxcan_host.c"), "-o", so]
  subprocess.run(cmd, check=True)
  return so


class Das3:
  """DAS_3 frames packed with the tree's DBC (checksum and COUNTER set)"""
  def __init__(self):
    sys.path.insert(0, os.path.join(BUILD, "opendbc_repo"))
    from opendbc.can.packer import CANPacker, set_value
    self.packer, self.set_value = CANPacker("chrysler_ram_dt_generated"), set_value
    self.msg = self.packer.dbc.name_to_msg["DAS_3"]

  def __call__(self, counter, active=1, decel_req=0, accel=ACC_DECEL_INACTIVE, torque=2400, prep=0):
    values = {"ACC_AVAILABLE": 1, "ACC_ACTIVE": active, "ENGINE_TORQUE_REQUEST": torque * 0.25 - 500,
              "ENGINE_TORQUE_REQUEST_MAX": 1, "ACC_DECEL": accel * 0.004885 - 16, "ACC_DECEL_REQ": decel_req,
              "GR_MAX_REQ": 9, "COLLISION_BRK_PREP": prep, "COUNTER": counter}
    dat = bytearray(self.packer.make_can_msg("DAS_3", 0, values)[1])
    sig = self.msg.sigs["CHECKSUM"]
    self.set_value(dat, sig, sig.calc_checksum(self.msg.address, sig, dat))
    return bytes(dat)


def counter_of(dat):
  return dat[6] >> 4


def other(i):
  return (OTHER, i.to_bytes(8, "little"))


@unittest.skipUnless(BUILD or os.environ.get("REQUIRE_PANDA_BUILD") == "1", "set PANDA_BUILD to a patched firmware build dir")
class TestF4BxcanHost(unittest.TestCase):
  @classmethod
  def setUpClass(cls):
    if not BUILD:
      raise AssertionError("REQUIRE_PANDA_BUILD=1 but PANDA_BUILD is not set")
    cls.lib = ffi.dlopen(build())
    cls.das_3 = Das3()
    from opendbc.car.structs import CarParams
    from opendbc.car.chrysler.values import ChryslerSafetyFlags
    assert (CHRYSLER, RAM_DT, RAMPILOT_LONG) == (CarParams.SafetyModel.chrysler, ChryslerSafetyFlags.RAM_DT,
                                                ChryslerSafetyFlags.RAMPILOT_LONG)

  def setUp(self, param=RAM_DT | RAMPILOT_LONG):
    self.assertTrue(self.lib.sim_init())
    self.assertEqual(0, self.lib.set_safety_hooks(CHRYSLER, param))
    self.now = 1_000_000
    self.lib.sim_set_timer(self.now)
    self.counter = 0
    self._buffers = []

  def tearDown(self):
    self.assertEqual(0, self.lib.sim_rx_release_errors)  # the receive interrupt released each frame once
    self.assertEqual(0, self.lib.sim_tx_overwrites)  # no frame in mailbox 0 was ever overwritten

  # ---- helpers
  def packet(self, addr, bus, dat):
    buf = ffi.new("uint32_t[%d]" % (SLOT // 4))
    self._buffers.append(buf)
    p = ffi.cast("CANPacket_t *", buf)
    p.addr, p.bus, p.extended, p.data_len_code = addr, bus, 0, 8
    for i, b in enumerate(dat):
      p.data[i] = b
    self.lib.can_set_checksum(p)
    return p

  def rx(self, can_number, addr, dat):
    """a frame arrives on that CAN; the receive interrupt runs"""
    self.assertTrue(self.lib.sim_rx(can_number, addr, False, dat, 8))
    self.lib.can_rx(can_number)

  def factory(self, dt=PERIOD, **kw):
    """the next factory DAS_3 on bus 2 (CAN3); returns its bytes"""
    self.now += dt
    self.lib.sim_set_timer(self.now)
    self.counter = (self.counter + 1) % 16
    dat = self.das_3(self.counter, **kw)
    self.rx(2, DAS_3, dat)
    return dat

  def comma(self, dat):
    """the comma's copy from the host (can_comms: can_send with the TX hook); True if the TX hook accepted it"""
    p = self.packet(DAS_3, 0, dat)
    before = self.lib.safety_tx_blocked
    self.lib.can_send(p, 0, False)
    return self.lib.safety_tx_blocked == before

  def take(self, ok=True):
    """the bus takes the frame in mailbox 0 (acknowledged unless ok=False); returns (addr, bytes) or None"""
    addr, ext, dlc, data = ffi.new("uint32_t *"), ffi.new("bool *"), ffi.new("uint8_t *"), ffi.new("uint8_t[8]")
    if not self.lib.sim_take_tx(0, ok, addr, ext, dlc, data):
      return None
    return addr[0], bytes(data[0:8])

  def drain_bus0(self):
    """bus 0 takes every frame, one per transmit interrupt; returns [(addr, bytes)] in the order sent"""
    sent = []
    for _ in range(1000):
      self.lib.process_can(0)
      frame = self.take()
      if frame is None:
        break
      sent.append(frame)
    self.assertEqual(0, self.lib.sim_queue_len(0))
    return sent

  def received(self):
    """everything reported to the host, in order: (addr, bus, returned, bytes)"""
    out, buf = [], ffi.new("uint32_t[%d]" % (SLOT // 4))
    p = ffi.cast("CANPacket_t *", buf)
    while self.lib.can_pop(self.lib.rx_q, p):
      out.append((p.addr, p.bus, p.returned, bytes(p.data[0:8])))
    return out

  def echoes(self):
    """bus 0 frames reported back to the host as returned (src 128), in order"""
    return [(a, d) for a, bus, ret, d in self.received() if ret and bus == 0]

  def fill(self, n, start=0):
    for i in range(start, start + n):
      self.rx(2, *other(i))

  def engage(self):
    """engaged with the comma sending: factory frames without braking are blocked. The engaging frame is forwarded
    (into mailbox 0 when bus 0 is idle); returns its bytes"""
    dat = self.factory()  # ACC_ACTIVE rising edge
    self.assertTrue(self.lib.sim_controls_allowed())
    self.assertFalse(self.comma(self.das_3(self.counter)))  # a repeat of the frame on bus 0: refused, but the comma is sending
    return dat

  # ---- tests
  def test_brake_frame_goes_first_and_older_copies_go(self):
    # The engaging factory frame waits in mailbox 0 for the bus. The comma's accepted copy and an ordinary forwarded
    # message wait in the queue. A factory frame with braking goes ahead of the queue and the comma's older copy is
    # removed, so the truck gets DAS_3 COUNTERs only forward: the engaging frame, the brake frame, then the other message.
    engaged = self.engage()
    blocked = self.factory(torque=TORQUE_INACTIVE)
    self.assertEqual(counter_of(engaged), self.lib.sim_das_3_bus0_counter())
    self.assertTrue(self.comma(blocked))  # accepted, queued behind the engaging frame
    self.assertEqual(counter_of(blocked), self.lib.sim_das_3_bus0_counter())
    self.rx(2, *other(0))  # some other factory message, forwarded to bus 0
    self.assertEqual(2, self.lib.sim_queue_len(0))
    overflow = self.lib.tx_buffer_overflow
    brake = self.factory(decel_req=1, accel=3000, torque=TORQUE_INACTIVE)
    self.assertEqual(overflow + 1, self.lib.tx_buffer_overflow)  # the comma's older copy
    self.assertEqual(counter_of(brake), self.lib.sim_das_3_bus0_counter())
    self.assertTrue(self.lib.sim_controls_allowed())
    sent = self.drain_bus0()
    self.assertEqual([(DAS_3, engaged), (DAS_3, brake), other(0)], sent)
    self.assertEqual(sent, self.echoes())

  def test_brake_frame_on_a_full_queue(self):
    # bus 0 stalled with one frame in mailbox 0 and the queue full of forwarded messages: a factory brake frame replaces
    # the oldest waiting one and is sent right after the mailbox frame; stock, it was lost
    self.fill(500)  # 0 in the mailbox, 1-415 queued; the rest are lost, as stock
    self.assertEqual(QUEUE, self.lib.sim_queue_len(0))
    overflow = self.lib.tx_buffer_overflow
    brake = self.factory(active=0, decel_req=1, accel=3000, torque=TORQUE_INACTIVE)
    self.assertEqual(overflow + 1, self.lib.tx_buffer_overflow)
    sent = self.drain_bus0()
    # the oldest waiting message (1) was replaced; the others follow in order
    self.assertEqual([other(0), (DAS_3, brake)] + [other(i) for i in range(2, QUEUE + 1)], sent)
    self.assertEqual(sent, self.echoes())

  def test_brake_frame_removes_an_older_das_3_from_a_full_queue(self):
    # the same with an older factory DAS_3 waiting: removing it makes room, and no other message is lost
    self.rx(2, *other(1000))  # into mailbox 0
    older = self.factory(active=0)  # disengaged: forwarded, waits
    self.fill(500)
    self.assertEqual(QUEUE, self.lib.sim_queue_len(0))
    overflow = self.lib.tx_buffer_overflow
    brake = self.factory(active=0, decel_req=1, accel=3000, torque=TORQUE_INACTIVE)
    self.assertEqual(overflow + 1, self.lib.tx_buffer_overflow)
    sent = self.drain_bus0()
    self.assertNotIn((DAS_3, older), sent)
    self.assertEqual([other(1000), (DAS_3, brake)] + [other(i) for i in range(QUEUE - 1)], sent)

  def test_option_off_queues_brake_frames_at_the_end(self):
    # without the option the brake frame joins the end of the queue, as stock
    self.setUp(param=RAM_DT)
    first = self.factory(active=0)
    self.rx(2, *other(0))
    brake = self.factory(active=0, decel_req=1, accel=3000, torque=TORQUE_INACTIVE)
    self.assertEqual([(DAS_3, first), other(0), (DAS_3, brake)], self.drain_bus0())

  def test_bad_checksum_brake_frame_gets_no_priority(self):
    # a DAS_3 with braking but a wrong checksum is not a frame the truck uses: forwarded as stock, at the end
    first = self.factory(active=0)
    self.rx(2, *other(0))
    self.counter = (self.counter + 1) % 16
    bad = bytearray(self.das_3(self.counter, active=0, decel_req=1, accel=3000, torque=TORQUE_INACTIVE))
    bad[7] ^= 0xFF
    self.rx(2, DAS_3, bytes(bad))
    self.assertEqual([(DAS_3, first), other(0), (DAS_3, bytes(bad))], self.drain_bus0())

  def test_ordinary_frames_keep_their_order(self):
    # disengaged with the option on: ordinary factory frames are forwarded in order, nothing removed
    frames = []
    for i in range(5):
      frames.append((DAS_3, self.factory(active=0)))
      self.rx(2, *other(i))
      frames.append(other(i))
    self.assertEqual(0, self.lib.tx_buffer_overflow)
    self.assertEqual(frames, self.drain_bus0())

  def test_dropped_comma_copy_is_undone(self):
    # bus 0 stalled with its queue full: the comma's accepted copy cannot be queued, so the rule's record of the truck's
    # DAS_3 goes back, and with nothing reaching bus 0 the delivery timeout ends the engagement
    engaged = self.engage()
    self.fill(500)
    self.assertEqual(QUEUE, self.lib.sim_queue_len(0))
    for _ in range(3):  # 20, 40, 60 ms
      blocked = self.factory(torque=TORQUE_INACTIVE)
      self.assertTrue(self.comma(blocked))  # the TX hook accepts it ...
      self.assertEqual(counter_of(engaged), self.lib.sim_das_3_bus0_counter())  # ... the queue was full: undone
      self.assertTrue(self.lib.sim_controls_allowed())
    self.factory(torque=TORQUE_INACTIVE)  # 80 ms without a DAS_3 on bus 0
    self.assertFalse(self.lib.sim_controls_allowed())

  def test_dropped_factory_frame_is_not_on_bus_0(self):
    # disengaged, queue full: a forwarded ordinary factory DAS_3 is lost, so the truck's COUNTER does not move and the
    # comma's byte-identical copy is allowed to fill the gap once there is room
    first = self.factory(active=0)  # into mailbox 0
    self.fill(500)
    lost = self.factory(active=0)
    self.assertEqual(counter_of(first), self.lib.sim_das_3_bus0_counter())
    sent = self.drain_bus0()  # bus 0 free again
    self.assertNotIn((DAS_3, lost), sent)
    self.assertTrue(self.comma(lost))
    self.assertEqual(counter_of(lost), self.lib.sim_das_3_bus0_counter())
    self.assertEqual([(DAS_3, lost)], self.drain_bus0())

  def test_frames_wait_for_the_mailbox(self):
    # bus 0 free: the first forwarded frame goes into mailbox 0 at once; the next waits in the queue until the bus has
    # taken the first, and the mailbox frame is never overwritten (checked in tearDown)
    self.rx(2, *other(1))
    self.rx(2, *other(2))
    self.assertTrue(self.lib.sim_tx_pending_now(0))
    self.lib.process_can(0)  # a transmit interrupt while the first frame is still in the mailbox
    self.assertEqual(1, self.lib.sim_queue_len(0))
    self.assertEqual([other(1), other(2)], self.drain_bus0())

  def test_older_das_3_in_the_mailbox_goes_first(self):
    # an older factory DAS_3 already in mailbox 0 is sent before the brake frame, which goes ahead of the queue: the
    # truck's COUNTER still only moves forward
    first = self.factory(active=0)  # forwarded straight into the mailbox
    self.rx(2, *other(0))
    brake = self.factory(active=0, decel_req=1, accel=3000, torque=TORQUE_INACTIVE)
    self.assertEqual([(DAS_3, first), (DAS_3, brake), other(0)], self.drain_bus0())

  def test_echo_comes_after_the_frame(self):
    # the F4 reports a forwarded frame back only after the bus took it: the received frame reaches the host first
    # (rampilot_long.Das3Delivery handles this order and the comma four's echo-first order)
    dat = self.factory(active=0)
    self.assertEqual([(DAS_3, 2, 0, dat)], self.received())
    self.assertEqual((DAS_3, dat), self.take())
    self.lib.process_can(0)  # the transmit interrupt of the completed request
    self.assertEqual([(DAS_3, 0, 1, dat)], self.received())

  def test_unacknowledged_frame_has_no_echo(self):
    # a request that completes without an acknowledgement (TXOK0 clear) is not reported back; the next frame goes out
    # and is reported once acknowledged
    self.rx(2, *other(1))
    self.rx(2, *other(2))
    self.assertEqual(other(1), self.take(ok=False))
    self.lib.process_can(0)
    self.assertEqual(other(2), self.take())
    self.lib.process_can(0)
    self.assertEqual([other(2)], self.echoes())

  def test_bus_error_aborts_the_brake_frame_in_the_mailbox(self):
    # Review S1 (12/2). Stock F4 driver behaviour, which this port does not change: every bxCAN error interrupt aborts
    # mailbox 0 (can_clear_send sets ABRQ0). A factory brake frame the bus has not taken yet is lost: no echo, the next
    # queued frame goes out, and the safety mode keeps the brake frame's COUNTER as the truck's (nothing reports the
    # abort). The factory module's next DAS_3 follows 20 ms later. Pinned here so a later fix shows up as a change.
    brake = self.factory(active=0, decel_req=1, accel=3000, torque=TORQUE_INACTIVE)  # bus 0 idle: into mailbox 0
    self.rx(2, *other(1))  # waits in the queue
    self.assertTrue(self.lib.sim_tx_pending_now(0))
    self.assertEqual(counter_of(brake), self.lib.sim_das_3_bus0_counter())
    self.lib.sim_error_irq(0, 1)  # a stuff error on bus 0, from any module's frame
    self.assertEqual(1, self.lib.sim_aborts)
    self.assertFalse(self.lib.sim_tx_pending_now(0))
    self.lib.process_can(0)  # the transmit interrupt of the aborted request: no echo, the next frame is loaded
    self.assertEqual(other(1), self.take())
    self.lib.process_can(0)
    self.assertEqual([other(1)], self.echoes())
    self.assertEqual(counter_of(brake), self.lib.sim_das_3_bus0_counter())

  def test_bus_error_with_an_empty_mailbox_loses_nothing(self):
    # an error interrupt while mailbox 0 is empty aborts nothing; the next frame goes out and is reported as usual
    self.lib.sim_error_irq(0, 6)  # a CRC error
    self.assertEqual(0, self.lib.sim_aborts)
    brake = self.factory(active=0, decel_req=1, accel=3000, torque=TORQUE_INACTIVE)
    self.assertEqual([(DAS_3, brake)], self.drain_bus0())

  def test_removed_copies_resume_the_host_link(self):
    # removing waiting messages frees queue slots: the host's CAN writes resume at once when every queue has room for a
    # full SPI transfer (170 messages)
    self.rx(2, *other(0))  # into mailbox 0
    for _ in range(300):
      self.factory(active=0, dt=0)  # ordinary DAS_3 frames, forwarded
    self.assertEqual(300, self.lib.sim_queue_len(0))
    resumes = self.lib.sim_spi_resumes
    self.factory(active=0, decel_req=1, accel=3000, torque=TORQUE_INACTIVE, dt=0)
    self.assertEqual(1, self.lib.sim_queue_len(0))
    self.assertEqual(resumes + 1, self.lib.sim_spi_resumes)


if __name__ == "__main__":
  unittest.main()
