// Host build of the comma three's F4 Panda CAN driver for rampilot/tests/test_f4_bxcan_host.py.
//
// The real board/drivers/bxcan.h (receive and transmit interrupts, with the RamPilot panda patches applied), the real
// board/drivers/can_common.h queues and the real opendbc safety code, compiled for the PC against simulated bxCAN
// registers. Compiled inside a patched panda tree (the laptop firmware build's tests/libpanda folder), with the include
// paths libpanda uses. Nothing here changes the driver: the simulation only answers its register reads and follows its
// register writes.
//
// The simulated controller, as the STM32F4 bxCAN that the Panda drives:
// - receive FIFO 0 holds up to 3 frames; the oldest is in sFIFOMailBox[0] until the driver releases it (RFOM0)
// - transmit mailbox 0 (the only one the Panda uses): the driver writes a frame and sets TXRQ; the mailbox stays full
//   (TME0 clear) until the simulated bus takes the frame (sim_take_tx), which completes the request (RQCP0) with TXOK0
//   set when another module acknowledged it, or clear when it did not. Requesting a transmission clears RQCP0/TXOK0.
#include <stdbool.h>

#include "fake_stm.h"
#include "config.h"
#include "can.h"

// ---- what the STM32F4 headers give bxcan.h: the register block it uses, bit fields (CMSIS values), IRQ numbers
typedef struct {
  volatile uint32_t TIR;
  volatile uint32_t TDTR;
  volatile uint32_t TDLR;
  volatile uint32_t TDHR;
} CAN_TxMailBox_TypeDef;
typedef struct {
  volatile uint32_t RIR;
  volatile uint32_t RDTR;
  volatile uint32_t RDLR;
  volatile uint32_t RDHR;
} CAN_FIFOMailBox_TypeDef;
typedef struct {
  volatile uint32_t TSR;
  volatile uint32_t RF0R;
  volatile uint32_t ESR;
  CAN_TxMailBox_TypeDef sTxMailBox[3];
  CAN_FIFOMailBox_TypeDef sFIFOMailBox[2];
} CAN_TypeDef;
CAN_TypeDef sim_can[3];
#define CAN1 (&sim_can[0])
#define CAN2 (&sim_can[1])
#define CAN3 (&sim_can[2])

#define CAN_TSR_TXOK0 (1UL << 1)
#define CAN_TSR_ALST0 (1UL << 2)
#define CAN_TSR_TERR0 (1UL << 3)
#define CAN_TSR_TME0 (1UL << 26)
// RQCP0 is read twice by process_can's test and written once to clear it (rc_w1: writing 1 clears RQCP0 and TXOK0);
// a plain struct cannot see that write, so every use is counted and the simulation reads the count after the call
uint32_t sim_rqcp0_use(void);
#define CAN_TSR_RQCP0 (sim_rqcp0_use())
// The FIFO 0 fill level: can_rx loops while it is non-zero and releases each frame by writing RFOM0. The release is
// counted when the driver names RFOM0, and the fill level mask (read once per loop) takes the release first.
uint32_t sim_rf0r_fmp0_mask(CAN_TypeDef *CANx);
uint32_t sim_rfom0_use(CAN_TypeDef *CANx);
#define CAN_RF0R_FMP0 (sim_rf0r_fmp0_mask(CANx))
#define CAN_RF0R_FOVR0 (1UL << 4)
#define CAN_RF0R_RFOM0 (sim_rfom0_use(CANx))
#define CAN_ESR_EWGF_Pos (0U)
#define CAN_ESR_EWGF (1UL << CAN_ESR_EWGF_Pos)
#define CAN_ESR_EPVF_Pos (1U)
#define CAN_ESR_EPVF (1UL << CAN_ESR_EPVF_Pos)
#define CAN_ESR_BOFF_Pos (2U)
#define CAN_ESR_BOFF (1UL << CAN_ESR_BOFF_Pos)
#define CAN_ESR_LEC_Pos (4U)
#define CAN_ESR_LEC (0x7UL << CAN_ESR_LEC_Pos)
#define CAN_ESR_TEC_Pos (16U)
#define CAN_ESR_TEC (0xFFUL << CAN_ESR_TEC_Pos)
#define CAN_ESR_REC_Pos (24U)
#define CAN_ESR_REC (0xFFUL << CAN_ESR_REC_Pos)

typedef enum {
  CAN1_TX_IRQn = 19, CAN1_RX0_IRQn = 20, CAN1_SCE_IRQn = 22,
  CAN2_TX_IRQn = 63, CAN2_RX0_IRQn = 64, CAN2_SCE_IRQn = 66,
  CAN3_TX_IRQn = 74, CAN3_RX0_IRQn = 75, CAN3_SCE_IRQn = 77,
} sim_irqn;
#define CAN_INTERRUPT_RATE 16000U

typedef struct harness_configuration harness_configuration;
void refresh_can_tx_slots_available(void);
uint32_t sim_spi_resumes = 0U;
uint32_t sim_usb_resumes = 0U;
void can_tx_comms_resume_usb(void) { sim_usb_resumes += 1U; }
void can_tx_comms_resume_spi(void) { sim_spi_resumes += 1U; }

#include "health.h"
#include "faults.h"
#include "libc.h"
#include "boards/board_declarations.h"
#include "opendbc/safety/safety.h"
#include "main_definitions.h"
#include "drivers/can_common.h"

typedef struct {
  uint32_t irq_type;
  void (*handler)(void);
  uint32_t call_counter;
  uint32_t call_rate;
  uint32_t max_call_rate;
  uint32_t call_rate_fault;
} sim_interrupt;
sim_interrupt interrupts[256];
#define REGISTER_INTERRUPT(irq_num, func_ptr, call_rate_max, rate_fault) \
  interrupts[irq_num].handler = (func_ptr);

#define LED_BLUE 2U
void led_set(uint8_t color, bool enabled) { (void)color; (void)enabled; }
uint32_t sim_resets = 0U;
bool llcan_set_speed(CAN_TypeDef *CANx, uint32_t speed, bool loopback, bool silent) {
  (void)CANx; (void)speed; (void)loopback; (void)silent;
  return true;
}
bool llcan_init(CAN_TypeDef *CANx) { (void)CANx; return true; }
// llbxcan.h's llcan_clear_send sets ABRQ0: the bxCAN aborts a transmission still pending in mailbox 0, completes the
// request without TXOK0 and empties the mailbox. The driver calls it on every error interrupt (update_can_health_pkt).
void sim_abort_tx(CAN_TypeDef *CANx);
void llcan_clear_send(CAN_TypeDef *CANx) { sim_resets += 1U; sim_abort_tx(CANx); }

// The driver's process_can, renamed so every call to process_can (from can_send, can_send_front and the tests) goes
// through the simulation's wrapper below, which shows the driver the controller's state and follows its writes
#define process_can process_can_driver
#include "drivers/bxcan.h"
#undef process_can

can_ring *rx_q = &can_rx_q;
can_ring *tx1_q = &can_tx1_q;
can_ring *tx2_q = &can_tx2_q;
can_ring *tx3_q = &can_tx3_q;

#include "comms_definitions.h"
#include "can_comms.h"

// ---- the simulation

#define SIM_RX_DEPTH 3U
typedef struct {
  uint32_t rir, rdtr, rdlr, rdhr;
} sim_frame;
static sim_frame sim_rx_fifo[3][SIM_RX_DEPTH];
static uint32_t sim_rx_count[3];
static uint32_t sim_rx_released[3];   // RFOM0 writes not yet applied
static bool sim_tx_pending[3];        // mailbox 0 holds a requested frame the bus has not taken
static bool sim_tx_complete[3];       // RQCP0: the last request completed
static bool sim_tx_ok[3];             // TXOK0: ... and was acknowledged
static uint32_t sim_rqcp0_uses = 0U;
uint32_t sim_rx_release_errors = 0U;  // releases of an empty FIFO
uint32_t sim_tx_overwrites = 0U;      // mailbox writes while a frame was still pending

uint32_t sim_rqcp0_use(void) {
  sim_rqcp0_uses += 1U;
  return 1UL;
}

static uint32_t sim_can_number(const CAN_TypeDef *CANx) {
  return (uint32_t)(CANx - &sim_can[0]);
}

static void sim_rx_load_head(uint32_t n) {
  if (sim_rx_count[n] > 0U) {
    sim_can[n].sFIFOMailBox[0].RIR = sim_rx_fifo[n][0].rir;
    sim_can[n].sFIFOMailBox[0].RDTR = sim_rx_fifo[n][0].rdtr;
    sim_can[n].sFIFOMailBox[0].RDLR = sim_rx_fifo[n][0].rdlr;
    sim_can[n].sFIFOMailBox[0].RDHR = sim_rx_fifo[n][0].rdhr;
  }
}

uint32_t sim_rfom0_use(CAN_TypeDef *CANx) {
  sim_rx_released[sim_can_number(CANx)] += 1U;
  return (1UL << 5);
}

// RF0R always reads with FMP0 = 3; the mask carries whether a frame is pending, so the answer does not depend on which
// operand of can_rx's test is read first
uint32_t sim_rf0r_fmp0_mask(CAN_TypeDef *CANx) {
  uint32_t n = sim_can_number(CANx);
  while (sim_rx_released[n] > 0U) {
    sim_rx_released[n] -= 1U;
    if (sim_rx_count[n] == 0U) {
      sim_rx_release_errors += 1U;
    } else {
      for (uint32_t i = 1U; i < sim_rx_count[n]; i++) {
        sim_rx_fifo[n][i - 1U] = sim_rx_fifo[n][i];
      }
      sim_rx_count[n] -= 1U;
      sim_rx_load_head(n);
    }
  }
  CANx->RF0R = 0x3U;
  return (sim_rx_count[n] > 0U) ? 0x3U : 0U;
}

static void sim_tsr_show(uint32_t n) {
  sim_can[n].TSR = (sim_tx_pending[n] ? 0U : CAN_TSR_TME0) | (sim_tx_complete[n] ? 1UL : 0U) |
                   ((sim_tx_complete[n] && sim_tx_ok[n]) ? CAN_TSR_TXOK0 : 0U);
}

// ABRQ0 (see llcan_clear_send above): a pending frame in mailbox 0 is aborted, not sent; the request completes with
// RQCP0 set and TXOK0 clear, so the next transmit interrupt reports no echo and loads the next queued frame
uint32_t sim_aborts = 0U;
void sim_abort_tx(CAN_TypeDef *CANx) {
  const uint32_t n = sim_can_number(CANx);
  if (sim_tx_pending[n]) {
    sim_can[n].sTxMailBox[0].TIR &= ~1UL;
    sim_tx_pending[n] = false;
    sim_tx_complete[n] = true;
    sim_tx_ok[n] = false;
    sim_aborts += 1U;
  }
  sim_tsr_show(n);
}

// A bus error on CAN can_number (last error code lec: 1 stuff, 2 form, 3 acknowledgement, 6 CRC, ...): the driver's
// error interrupt, which records the error and aborts mailbox 0 whatever the error was
void sim_error_irq(uint8_t can_number, uint32_t lec) {
  sim_can[can_number].ESR = (lec & 0x7U) << CAN_ESR_LEC_Pos;
  can_sce(can_number);
  sim_can[can_number].ESR = 0U;
}

// The transmit interrupt (and every call from can_send): the driver sees the controller's state, then the simulation
// applies what it wrote: an RQCP0 clear, and a new request (TXRQ set in mailbox 0's TIR)
void process_can(uint8_t can_number) {
  if (can_number >= 3U) {
    process_can_driver(can_number);
    return;
  }
  const uint32_t n = can_number;
  const bool pending_before = sim_tx_pending[n];
  if (!pending_before) {
    sim_can[n].sTxMailBox[0].TIR &= ~1UL;  // TXRQ reads clear while the mailbox is empty
  }
  sim_tsr_show(n);
  const CAN_TxMailBox_TypeDef mb_before = sim_can[n].sTxMailBox[0];
  sim_rqcp0_uses = 0U;
  process_can_driver(can_number);
  if (sim_rqcp0_uses >= 3U) {  // tested twice, then the clearing write
    sim_tx_complete[n] = false;
    sim_tx_ok[n] = false;
  }
  if ((sim_can[n].sTxMailBox[0].TIR & 1UL) != 0U) {
    if (pending_before) {
      // the driver writes the mailbox only when TME0 reads set: a changed mailbox here is a frame overwritten
      const CAN_TxMailBox_TypeDef *mb = &sim_can[n].sTxMailBox[0];
      if ((mb->TIR != mb_before.TIR) || (mb->TDTR != mb_before.TDTR) || (mb->TDLR != mb_before.TDLR) ||
          (mb->TDHR != mb_before.TDHR)) {
        sim_tx_overwrites += 1U;
      }
    } else {
      sim_tx_pending[n] = true;
      sim_tx_complete[n] = false;  // requesting a transmission clears RQCP0 and TXOK0
      sim_tx_ok[n] = false;
    }
  }
  sim_tsr_show(n);
}

// Set up a reset controller and driver state
bool sim_init(void) {
  for (uint32_t n = 0U; n < 3U; n++) {
    memset((void *)&sim_can[n], 0, sizeof(sim_can[n]));
    sim_can[n].RF0R = 0x3U;  // see sim_rf0r_fmp0_mask: FMP0 always reads 3, whichever operand is read first
    sim_rx_count[n] = 0U;
    sim_rx_released[n] = 0U;
    sim_tx_pending[n] = false;
    sim_tx_complete[n] = false;
    sim_tx_ok[n] = false;
    sim_tsr_show(n);
  }
  sim_rx_release_errors = 0U;
  sim_tx_overwrites = 0U;
  sim_aborts = 0U;
  for (uint8_t i = 0U; i < PANDA_BUS_CNT; i++) {
    can_clear(can_queues[i]);
  }
  can_clear(&can_rx_q);
  tx_buffer_overflow = 0U;
  rx_buffer_overflow = 0U;
  safety_tx_blocked = 0U;
  sim_spi_resumes = 0U;
  sim_usb_resumes = 0U;
  return true;
}

// A frame arrives on CAN can_number (0 = bus 0, 2 = bus 2): it goes into receive FIFO 0; call can_rx to handle it
bool sim_rx(uint8_t can_number, uint32_t addr, bool extended, const uint8_t *data, uint8_t dlc) {
  if ((can_number >= 3U) || (sim_rx_count[can_number] >= SIM_RX_DEPTH) || (dlc > 8U)) {
    return false;
  }
  uint8_t b[8] = {0U};
  for (uint32_t i = 0U; i < dlc; i++) {
    b[i] = data[i];
  }
  sim_frame *f = &sim_rx_fifo[can_number][sim_rx_count[can_number]];
  f->rir = extended ? ((addr << 3) | (1UL << 2)) : (addr << 21);
  f->rdtr = dlc;
  f->rdlr = b[0] | ((uint32_t)b[1] << 8) | ((uint32_t)b[2] << 16) | ((uint32_t)b[3] << 24);
  f->rdhr = b[4] | ((uint32_t)b[5] << 8) | ((uint32_t)b[6] << 16) | ((uint32_t)b[7] << 24);
  sim_rx_count[can_number] += 1U;
  if (sim_rx_count[can_number] == 1U) {
    sim_rx_load_head(can_number);
  }
  return true;
}

// The bus takes the frame in mailbox 0, if one is pending: copied out; the request completes, acknowledged (ok) or
// not. The driver's transmit interrupt (process_can) then reports an acknowledged frame back and loads the next one.
bool sim_take_tx(uint8_t can_number, bool ok, uint32_t *addr, bool *extended, uint8_t *dlc, uint8_t *data) {
  if ((can_number >= 3U) || !sim_tx_pending[can_number]) {
    return false;
  }
  const CAN_TxMailBox_TypeDef *mb = &sim_can[can_number].sTxMailBox[0];
  *extended = ((mb->TIR >> 2) & 1U) != 0U;
  *addr = *extended ? ((mb->TIR >> 3) & 0x1FFFFFFFU) : ((mb->TIR >> 21) & 0x7FFU);
  *dlc = (uint8_t)(mb->TDTR & 0xFU);
  for (uint32_t i = 0U; i < 4U; i++) {
    data[i] = (uint8_t)(mb->TDLR >> (8U * i));
    data[i + 4U] = (uint8_t)(mb->TDHR >> (8U * i));
  }
  sim_can[can_number].sTxMailBox[0].TIR &= ~1UL;  // TXRQ cleared by the controller: the mailbox is empty
  sim_tx_pending[can_number] = false;
  sim_tx_complete[can_number] = true;
  sim_tx_ok[can_number] = ok;
  sim_tsr_show(can_number);
  return true;
}

bool sim_tx_pending_now(uint8_t can_number) {
  return sim_tx_pending[can_number];
}

void sim_set_timer(uint32_t t) {
  timer.CNT = t;
}

// the Chrysler RamPilot long state these tests read (static in chrysler.h, the same translation unit)
int sim_das_3_bus0_counter(void) {
  return chrysler_das_3_bus0_counter_valid ? (int)chrysler_das_3_bus0_counter : -1;
}
bool sim_controls_allowed(void) {
  return controls_allowed;
}
uint32_t sim_queue_len(uint8_t bus) {
  const can_ring *q = can_queues[bus];
  return (q->w_ptr + q->fifo_size - q->r_ptr) % q->fifo_size;
}
