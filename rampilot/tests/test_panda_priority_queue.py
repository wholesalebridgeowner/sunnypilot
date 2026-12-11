"""Host tests of the RamPilot priority forwarding queue (rampilot/panda-patches/0002-priority-forwarding.patch).

They load a libpanda.so built from the patched panda tree of the comma three's firmware build
(<build dir>/panda/tests/libpanda/libpanda.so, built there with that tree's tests/libpanda/SConscript flags): the same
board/drivers/can_common.h source as the F4 firmware, compiled for the PC, where the interrupt locks are no-ops and
process_can does nothing (so the queues can be inspected).

  LIBPANDA=<path to libpanda.so> python -m pytest rampilot/tests/test_panda_priority_queue.py

Without LIBPANDA every test is skipped, with that reason, unless REQUIRE_LIBPANDA=1 (the firmware build sets it),
which makes that a failure.
"""
import os
import random
import unittest

from cffi import FFI

LIBPANDA = os.environ.get("LIBPANDA", "")
FIFO_SIZE = 416        # CAN_TX_BUFFER_SIZE: one slot stays empty, so a queue holds 415 messages
CAPACITY = FIFO_SIZE - 1
DAS_3 = 0x99           # the Ram DT factory DAS_3, the message Chrysler RamPilot long gives priority
OTHER = 0x2A6          # some other identifier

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
extern can_ring *tx2_q;
extern can_ring *tx3_q;
extern uint32_t tx_buffer_overflow;
bool can_pop(can_ring *q, CANPacket_t *elem);
bool can_push(can_ring *q, const CANPacket_t *elem);
uint32_t can_push_front(can_ring *q, const CANPacket_t *elem);
void can_send_front(const CANPacket_t *to_push, uint8_t bus_number);
uint32_t can_slots_empty(const can_ring *q);
void can_clear(can_ring *q);
""")


# In C, CANPacket_t is packed and aligned(4): 70 bytes of fields, 72 bytes per message (queue slots, and what can_pop
# copies). cffi has no aligned(4), so its CANPacket_t is 70 bytes: messages live in 72-byte buffers, and queue slots
# are read at 72-byte steps.
SLOT = 72
_buffers = []  # keeps the buffers alive


def new_packet():
  buf = ffi.new("uint32_t[%d]" % (SLOT // 4))
  _buffers.append(buf)
  return ffi.cast("CANPacket_t *", buf)


def slot(q, i):
  return ffi.cast("CANPacket_t *", ffi.cast("char *", q.elems) + i * SLOT)


def packet(addr, seq, extended=None):
  """An 8-byte message; seq (bytes 0-3) tells messages with the same identifier apart"""
  p = new_packet()
  p.extended = (1 if addr >= 0x800 else 0) if extended is None else extended
  p.addr = addr
  p.bus = 0
  p.data_len_code = 8  # 8 bytes
  for i in range(4):
    p.data[i] = (seq >> (8 * i)) & 0xFF
  return p


def packet_of(k):
  """the message with key k = (addr, extended, seq)"""
  return packet(k[0], k[2], extended=k[1])


def key(p):
  return (int(p.addr), int(p.extended), sum(int(p.data[i]) << (8 * i) for i in range(4)))


class Model:
  """The intended behaviour: can_push and can_pop as stock, can_push_front as described in the patch"""
  def __init__(self):
    self.items = []

  def push(self, k):
    if len(self.items) < CAPACITY:
      self.items.append(k)
      return True
    return False

  def pop(self):
    return self.items.pop(0) if self.items else None

  def push_front(self, k):
    same = [x for x in self.items if x[:2] == k[:2]]
    self.items = [x for x in self.items if x[:2] != k[:2]]
    dropped = len(same)
    if len(self.items) == CAPACITY:
      self.items[0] = k
      dropped += 1
    else:
      self.items.insert(0, k)
    return dropped


@unittest.skipUnless(LIBPANDA or os.environ.get("REQUIRE_LIBPANDA") == "1",
                     "set LIBPANDA to the patched build's tests/libpanda/libpanda.so")
class TestPriorityQueue(unittest.TestCase):
  @classmethod
  def setUpClass(cls):
    if not LIBPANDA:
      raise AssertionError("REQUIRE_LIBPANDA=1 but LIBPANDA is not set")
    cls.lib = ffi.dlopen(LIBPANDA)

  def setUp(self):
    _buffers.clear()
    self.assertEqual(70, ffi.sizeof("CANPacket_t"))
    for q in (self.lib.tx1_q, self.lib.tx2_q, self.lib.tx3_q):
      self.lib.can_clear(q)
    self.q = self.lib.tx1_q
    self.assertEqual(FIFO_SIZE, self.q.fifo_size)

  def contents(self, q=None):
    """the waiting messages, oldest first, read without popping"""
    q = q or self.q
    n = (q.w_ptr - q.r_ptr) % q.fifo_size
    return [key(slot(q, (q.r_ptr + i) % q.fifo_size)) for i in range(n)]

  def drain(self, q=None):
    q = q or self.q
    out, p = [], new_packet()
    while self.lib.can_pop(q, p):
      out.append(key(p))
    return out

  def fill(self, n, addr=OTHER, start=0):
    for seq in range(start, start + n):
      self.assertTrue(self.lib.can_push(self.q, packet(addr, seq)))

  def test_empty_queue(self):
    self.assertEqual(0, self.lib.can_push_front(self.q, packet(DAS_3, 7)))
    self.assertEqual([(DAS_3, 0, 7)], self.drain())
    self.assertEqual(CAPACITY, self.lib.can_slots_empty(self.q))

  def test_fill_levels(self):
    # Codex's ring test for the comma four (CODEX-H7-QUEUE-STALL-REPLAY.md: the marker entered behind 414 messages with one
    # slot free, and was lost with none; can_common.h is the same on the F4), on the patched queue: the priority message is
    # first at every fill level and never lost
    for free in (CAPACITY, 2, 1, 0):
      with self.subTest(free=free):
        self.setUp()
        waiting = CAPACITY - free
        self.fill(waiting)
        dropped = self.lib.can_push_front(self.q, packet(DAS_3, 999))
        self.assertEqual(1 if free == 0 else 0, dropped)
        out = self.drain()
        self.assertEqual((DAS_3, 0, 999), out[0])
        # the others keep their order; with the queue full the oldest one was replaced
        expected = [(OTHER, 0, s) for s in range(1 if free == 0 else 0, waiting)]
        self.assertEqual(expected, out[1:])

  def test_same_identifier_removed(self):
    for k in ((OTHER, 0), (DAS_3, 1), (0x100, 0), (DAS_3, 2), (0x101, 0)):
      self.assertTrue(self.lib.can_push(self.q, packet(*k)))
    self.assertEqual(2, self.lib.can_push_front(self.q, packet(DAS_3, 3)))
    self.assertEqual([(DAS_3, 0, 3), (OTHER, 0, 0), (0x100, 0, 0), (0x101, 0, 0)], self.drain())

  def test_extended_identifier_with_same_number_kept(self):
    self.assertTrue(self.lib.can_push(self.q, packet(DAS_3, 1, extended=1)))
    self.assertTrue(self.lib.can_push(self.q, packet(DAS_3, 2)))
    self.assertEqual(1, self.lib.can_push_front(self.q, packet(DAS_3, 3)))
    self.assertEqual([(DAS_3, 0, 3), (DAS_3, 1, 1)], self.drain())

  def test_full_queue_with_same_identifier(self):
    # removing the older copy makes room: nothing else is lost
    self.fill(200)
    self.assertTrue(self.lib.can_push(self.q, packet(DAS_3, 1)))
    self.fill(CAPACITY - 201, start=200)
    self.assertEqual(0, self.lib.can_slots_empty(self.q))
    self.assertEqual(1, self.lib.can_push_front(self.q, packet(DAS_3, 2)))
    self.assertEqual([(DAS_3, 0, 2)] + [(OTHER, 0, s) for s in range(CAPACITY - 1)], self.drain())

  def test_wraparound(self):
    # the queue's slots wrap around: start the waiting messages at every position near the end, and at slot 0
    for start in (0, 1, FIFO_SIZE - 3, FIFO_SIZE - 2, FIFO_SIZE - 1):
      with self.subTest(start=start):
        self.setUp()
        self.fill(start)
        self.assertEqual(start, len(self.drain()))
        self.assertEqual(start, self.q.r_ptr)
        model = Model()
        for seq in range(6):
          k = (DAS_3 if seq % 2 else OTHER, 0, seq)
          self.assertTrue(self.lib.can_push(self.q, packet_of(k)))
          model.push(k)
        self.assertEqual(model.push_front((DAS_3, 0, 100)), self.lib.can_push_front(self.q, packet(DAS_3, 100)))
        self.assertEqual(model.items, self.contents())
        self.assertEqual(model.items, self.drain())

  def test_random_against_model(self):
    # 40,000 random pushes, pops and priority pushes (four identifiers, one of them extended), the queue's start
    # position random, checked against the model after every step without popping
    rng = random.Random(20261201)
    ids = ((DAS_3, 0), (DAS_3, 1), (OTHER, 0), (0x101, 0))
    for _round in range(8):
      self.setUp()
      self.fill(rng.randrange(FIFO_SIZE))
      self.drain()
      model = Model()
      seq = 0
      for _ in range(5000):
        op = rng.random()
        seq += 1
        if op < 0.45:
          k = (*rng.choice(ids), seq)
          self.assertEqual(model.push(k), self.lib.can_push(self.q, packet_of(k)))
        elif op < 0.85:
          p = new_packet()
          got = key(p) if self.lib.can_pop(self.q, p) else None
          self.assertEqual(model.pop(), got)
        else:
          k = (*rng.choice(ids), seq)
          self.assertEqual(model.push_front(k), self.lib.can_push_front(self.q, packet_of(k)))
        self.assertEqual(CAPACITY - len(model.items), self.lib.can_slots_empty(self.q))
        self.assertEqual(model.items, self.contents())
      # also against a full queue
      while model.push((OTHER, 0, seq)):
        self.assertTrue(self.lib.can_push(self.q, packet(OTHER, seq)))
        seq += 1
      self.assertEqual(model.push_front((0x101, 0, seq)), self.lib.can_push_front(self.q, packet(0x101, seq)))
      self.assertEqual(model.items, self.drain())

  def test_send_front(self):
    # can_send_front puts the message at the head of the destination bus's queue and counts what it removed or
    # replaced as tx_buffer_overflow; a bus number past the last bus does nothing
    queues = (self.lib.tx1_q, self.lib.tx2_q, self.lib.tx3_q)
    for bus, q in enumerate(queues):
      self.assertTrue(self.lib.can_push(q, packet(OTHER, 1)))
      self.assertTrue(self.lib.can_push(q, packet(DAS_3, 2)))
      before = self.lib.tx_buffer_overflow
      self.lib.can_send_front(packet(DAS_3, 3), bus)
      self.assertEqual(before + 1, self.lib.tx_buffer_overflow)
      self.assertEqual([(DAS_3, 0, 3), (OTHER, 0, 1)], self.contents(q))
    before = self.lib.tx_buffer_overflow
    for bus in (3, 4, 255):
      self.lib.can_send_front(packet(DAS_3, 4), bus)
    self.assertEqual(before, self.lib.tx_buffer_overflow)
    for q in queues:
      self.assertEqual([(DAS_3, 0, 3), (OTHER, 0, 1)], self.contents(q))


if __name__ == "__main__":
  unittest.main()
