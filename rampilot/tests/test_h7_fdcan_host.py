"""The comma four's Panda CAN path end to end on the PC: the real fdcan.h receive and transmit interrupts with the
RamPilot panda patches, the real can_common.h queues and the real Chrysler safety rule, on simulated FDCAN registers
(rampilot/tests/h7_fdcan_host.c).

  PANDA_BUILD=<firmware build dir with the patched panda/ and opendbc_repo/> python -m pytest rampilot/tests/test_h7_fdcan_host.py

The build dir is what build_fw_four.sh makes (for example /root/four-long-fw/cand-A). Without PANDA_BUILD every test is
skipped with that reason, unless REQUIRE_PANDA_BUILD=1 (the firmware build sets it), which makes that a failure.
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
PERIOD = 20000  # us between factory DAS_3 frames
TORQUE_INACTIVE, ACC_DECEL_INACTIVE = 2000, 4094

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
extern uint32_t sim_rx_ack_errors;
bool sim_init(void);
bool sim_rx(uint8_t can_number, uint32_t addr, bool extended, const uint8_t *data, uint8_t dlc);
void sim_tx_busy(uint8_t can_number, bool busy);
bool sim_take_tx(uint8_t can_number, uint32_t *addr, bool *extended, uint8_t *dlc, uint8_t *data);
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
  out = tempfile.mkdtemp(prefix="h7host-")
  so = os.path.join(out, "h7_fdcan_host.so")
  panda = os.path.join(BUILD, "panda")
  cmd = ["gcc", "-shared", "-fPIC", "-nostdlib", "-fno-builtin", "-std=gnu11", "-Wfatal-errors", "-Wno-pointer-to-int-cast",
         "-Wno-int-to-pointer-cast", f"-I{panda}/tests/libpanda", f"-I{panda}", f"-I{panda}/board",
         f"-I{os.path.join(BUILD, 'opendbc_repo')}", os.path.join(HERE, "h7_fdcan_host.c"), "-o", so]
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


@unittest.skipUnless(BUILD or os.environ.get("REQUIRE_PANDA_BUILD") == "1", "set PANDA_BUILD to a patched firmware build dir")
class TestH7FdcanHost(unittest.TestCase):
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
    self.assertEqual(0, self.lib.sim_rx_ack_errors)  # the receive interrupt acknowledged each element in order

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
    """a frame arrives on that FDCAN; the receive interrupt runs"""
    self.assertTrue(self.lib.sim_rx(can_number, addr, False, dat, 8))
    self.lib.can_rx(can_number)

  def factory(self, dt=PERIOD, **kw):
    """the next factory DAS_3 on bus 2 (FDCAN3); returns its bytes"""
    self.now += dt
    self.lib.sim_set_timer(self.now)
    self.counter = (self.counter + 1) % 16
    dat = self.das_3(self.counter, **kw)
    self.rx(2, DAS_3, dat)
    return dat

  def comma(self, dat):
    """the comma's copy over SPI (can_comms: can_send with the TX hook)"""
    p = self.packet(DAS_3, 0, dat)
    before = self.lib.safety_tx_blocked
    self.lib.can_send(p, 0, False)
    return self.lib.safety_tx_blocked == before

  def drain_bus0(self):
    """free bus 0: the TX FIFO takes one frame per transmit interrupt; returns [(addr, bytes)] in the order sent"""
    self.lib.sim_tx_busy(0, False)
    sent = []
    addr, ext, dlc, data = ffi.new("uint32_t *"), ffi.new("bool *"), ffi.new("uint8_t *"), ffi.new("uint8_t[64]")
    for _ in range(1000):
      self.lib.process_can(0)
      if not self.lib.sim_take_tx(0, addr, ext, dlc, data):
        break
      sent.append((addr[0], bytes(data[0:8])))
    return sent

  def echoes(self):
    """bus 0 frames reported back to the host as returned (src 128), in order"""
    out, buf = [], ffi.new("uint32_t[%d]" % (SLOT // 4))
    p = ffi.cast("CANPacket_t *", buf)
    while self.lib.can_pop(self.lib.rx_q, p):
      if p.returned and p.bus == 0:
        out.append((p.addr, bytes(p.data[0:8])))
    return out

  def engage(self):
    """engaged with the comma sending: factory frames without braking are blocked"""
    self.factory()  # ACC_ACTIVE rising edge
    self.assertTrue(self.lib.sim_controls_allowed())
    self.assertFalse(self.comma(self.das_3(self.counter)))  # a repeat of the frame on bus 0: refused, but the comma is sending

  # ---- tests
  def test_brake_frame_goes_first_and_older_copies_go(self):
    # Bus 0 busy: the factory frame that engaged and the comma's accepted copy wait in the queue, with an ordinary
    # forwarded message. A factory frame with braking goes ahead of all of them and both older DAS_3 frames are
    # removed, so the truck gets DAS_3 COUNTERs only forward: the brake frame, then the other message.
    self.lib.sim_tx_busy(0, True)
    self.engage()
    engaged = self.counter
    blocked = self.factory(torque=TORQUE_INACTIVE)
    self.assertEqual(engaged, self.lib.sim_das_3_bus0_counter())
    self.assertTrue(self.comma(blocked))  # accepted, queued behind the engagement frame
    self.assertEqual(counter_of(blocked), self.lib.sim_das_3_bus0_counter())
    self.rx(2, 0x2A6, bytes(8))  # some other factory message, forwarded to bus 0
    self.assertEqual(3, self.lib.sim_queue_len(0))
    overflow = self.lib.tx_buffer_overflow
    brake = self.factory(decel_req=1, accel=3000, torque=TORQUE_INACTIVE)
    self.assertEqual(overflow + 2, self.lib.tx_buffer_overflow)  # the two older DAS_3 frames
    self.assertEqual(counter_of(brake), self.lib.sim_das_3_bus0_counter())
    self.assertTrue(self.lib.sim_controls_allowed())
    sent = self.drain_bus0()
    self.assertEqual([(DAS_3, brake), (0x2A6, bytes(8))], sent)
    self.assertEqual(sent, self.echoes())

  def test_brake_frame_on_a_full_queue(self):
    # bus 0 stalled and its queue full of forwarded messages: a factory brake frame replaces the oldest one and is sent
    # first; stock, it was lost
    self.lib.sim_tx_busy(0, True)
    for i in range(500):  # 415 fit; the rest are lost, as stock
      self.rx(2, 0x2A6, i.to_bytes(8, "little"))
    self.assertEqual(415, self.lib.sim_queue_len(0))
    overflow = self.lib.tx_buffer_overflow
    brake = self.factory(active=0, decel_req=1, accel=3000, torque=TORQUE_INACTIVE)
    self.assertEqual(overflow + 1, self.lib.tx_buffer_overflow)
    sent = self.drain_bus0()
    self.assertEqual((DAS_3, brake), sent[0])
    # the oldest waiting message (0) was replaced; the others follow in order
    self.assertEqual([(0x2A6, i.to_bytes(8, "little")) for i in range(1, 415)], sent[1:])

  def test_brake_frame_removes_an_older_das_3_from_a_full_queue(self):
    # the same with an older factory DAS_3 waiting: removing it makes room, and no other message is lost
    self.lib.sim_tx_busy(0, True)
    self.factory(active=0)  # disengaged: forwarded, waits
    for i in range(500):
      self.rx(2, 0x2A6, i.to_bytes(8, "little"))
    overflow = self.lib.tx_buffer_overflow
    brake = self.factory(active=0, decel_req=1, accel=3000, torque=TORQUE_INACTIVE)
    self.assertEqual(overflow + 1, self.lib.tx_buffer_overflow)
    sent = self.drain_bus0()
    self.assertEqual([(DAS_3, brake)] + [(0x2A6, i.to_bytes(8, "little")) for i in range(414)], sent)

  def test_option_off_queues_brake_frames_at_the_end(self):
    # without the option the brake frame joins the end of the queue, as stock
    self.setUp(param=RAM_DT)
    self.lib.sim_tx_busy(0, True)
    first = self.factory(active=0)
    self.rx(2, 0x2A6, bytes(8))
    brake = self.factory(active=0, decel_req=1, accel=3000, torque=TORQUE_INACTIVE)
    self.assertEqual([(DAS_3, first), (0x2A6, bytes(8)), (DAS_3, brake)], self.drain_bus0())

  def test_ordinary_frames_keep_their_order(self):
    # disengaged with the option on: ordinary factory frames are forwarded in order, nothing removed
    self.lib.sim_tx_busy(0, True)
    frames = []
    for i in range(5):
      frames.append((DAS_3, self.factory(active=0)))
      self.rx(2, 0x2A6, bytes([i] * 8))
      frames.append((0x2A6, bytes([i] * 8)))
    self.assertEqual(0, self.lib.tx_buffer_overflow)
    self.assertEqual(frames, self.drain_bus0())

  def test_dropped_comma_copy_is_undone(self):
    # bus 0 stalled with its queue full: the comma's accepted copy cannot be queued, so the rule's record of the truck's
    # DAS_3 goes back, and with nothing reaching bus 0 the delivery timeout ends the engagement
    self.lib.sim_tx_busy(0, True)
    self.engage()
    engaged = self.counter
    for i in range(500):
      self.rx(2, 0x2A6, i.to_bytes(8, "little"))
    self.assertEqual(415, self.lib.sim_queue_len(0))
    for _ in range(3):  # 20, 40, 60 ms
      blocked = self.factory(torque=TORQUE_INACTIVE)
      self.assertTrue(self.comma(blocked))  # the TX hook accepts it ...
      self.assertEqual(engaged, self.lib.sim_das_3_bus0_counter())  # ... the queue was full: undone
      self.assertTrue(self.lib.sim_controls_allowed())
    self.factory(torque=TORQUE_INACTIVE)  # 80 ms without a DAS_3 on bus 0
    self.assertFalse(self.lib.sim_controls_allowed())

  def test_dropped_factory_frame_is_not_on_bus_0(self):
    # disengaged, queue full: a forwarded ordinary factory DAS_3 is lost, so the truck's COUNTER does not move and the
    # comma's byte-identical copy may fill the gap once there is room
    self.lib.sim_tx_busy(0, True)
    first = self.factory(active=0)
    for i in range(500):
      self.rx(2, 0x2A6, i.to_bytes(8, "little"))
    lost = self.factory(active=0)
    self.assertEqual(counter_of(first), self.lib.sim_das_3_bus0_counter())
    self.drain_bus0()  # bus 0 free again
    self.assertTrue(self.comma(lost))
    self.assertEqual(counter_of(lost), self.lib.sim_das_3_bus0_counter())

  def test_frames_wait_for_the_transmit_buffer(self):
    # bus 0 free: the first forwarded frame goes into the controller's one-element buffer at once; the next waits in the
    # queue until the bus has taken it, and none is overwritten
    self.lib.sim_tx_busy(0, False)
    self.rx(2, 0x2A6, bytes([1] * 8))
    self.rx(2, 0x2A6, bytes([2] * 8))
    self.lib.process_can(0)  # a transmit interrupt while the first frame is still in the buffer
    self.assertEqual(1, self.lib.sim_queue_len(0))
    self.assertEqual([(0x2A6, bytes([1] * 8)), (0x2A6, bytes([2] * 8))], self.drain_bus0())

  def test_older_das_3_in_the_transmit_buffer_goes_first(self):
    # an older factory DAS_3 already in the controller's buffer is sent before the brake frame, which goes ahead of the
    # queue: the truck's COUNTER still only moves forward
    self.lib.sim_tx_busy(0, False)
    first = self.factory(active=0)  # forwarded straight into the buffer
    self.rx(2, 0x2A6, bytes(8))
    brake = self.factory(active=0, decel_req=1, accel=3000, torque=TORQUE_INACTIVE)
    self.assertEqual([(DAS_3, first), (DAS_3, brake), (0x2A6, bytes(8))], self.drain_bus0())

  def test_idle_bus_echo_comes_before_the_frame(self):
    # bus 0 idle: forwarding sends the frame at once, and its echo enters the host's receive queue before the received
    # frame itself (the order rampilot_long.Das3Delivery handles)
    self.lib.sim_tx_busy(0, False)
    dat = self.factory(active=0)
    order, buf = [], ffi.new("uint32_t[%d]" % (SLOT // 4))
    p = ffi.cast("CANPacket_t *", buf)
    while self.lib.can_pop(self.lib.rx_q, p):
      order.append((p.addr, p.bus, p.returned, bytes(p.data[0:8])))
    self.assertEqual([(DAS_3, 0, 1, dat), (DAS_3, 2, 0, dat)], order)

  def test_removed_copies_resume_the_host_link(self):
    # removing waiting messages frees queue slots: the host's CAN writes resume at once when every queue has room for a
    # full SPI transfer (170 messages)
    self.lib.sim_tx_busy(0, True)
    for _ in range(300):
      self.factory(active=0, dt=0)  # ordinary DAS_3 frames, forwarded
    self.assertEqual(300, self.lib.sim_queue_len(0))
    resumes = self.lib.sim_spi_resumes
    self.factory(active=0, decel_req=1, accel=3000, torque=TORQUE_INACTIVE, dt=0)
    self.assertEqual(1, self.lib.sim_queue_len(0))
    self.assertEqual(resumes + 1, self.lib.sim_spi_resumes)


if __name__ == "__main__":
  unittest.main()
