// Host build of the comma four's Panda CAN driver for rampilot/tests/test_h7_fdcan_host.py.
//
// The real board/drivers/fdcan.h (receive and transmit interrupts, with the RamPilot panda patches applied), the real
// board/drivers/can_common.h queues and the real opendbc safety code, compiled for the PC against simulated FDCAN
// registers and message RAM. Compiled inside a patched panda tree (the laptop firmware build's tests/libpanda folder),
// with the include paths libpanda uses. Nothing here changes the driver: the simulation only answers its register
// reads and records its writes.
#include <stdbool.h>
#include <sys/mman.h>

#include "fake_stm.h"
#include "config.h"
#include "can.h"

// ---- what the STM32H7 headers give fdcan.h: the register block it uses, bit fields (CMSIS values), IRQ numbers
typedef struct {
  volatile uint32_t IR;
  volatile uint32_t RXF0S;
  volatile uint32_t RXF0A;
  volatile uint32_t TXFQS;
  volatile uint32_t TXBAR;
  volatile uint32_t PSR;
  volatile uint32_t ECR;
} FDCAN_GlobalTypeDef;
FDCAN_GlobalTypeDef sim_fdcan[3];
#define FDCAN1 (&sim_fdcan[0])
#define FDCAN2 (&sim_fdcan[1])
#define FDCAN3 (&sim_fdcan[2])

#define FDCAN_IR_RF0N (1UL << 0)
#define FDCAN_IR_RF0L (1UL << 3)
#define FDCAN_IR_TFE (1UL << 11)
#define FDCAN_IR_EP (1UL << 23)
#define FDCAN_IR_BO (1UL << 25)
#define FDCAN_IR_PEA (1UL << 27)
#define FDCAN_IR_PED (1UL << 28)
#define FDCAN_RXF0S_F0GI_Pos (8U)
#define FDCAN_RXF0S_F0F (1UL << 24)
#define FDCAN_TXFQS_TFFL (0x3FUL)
#define FDCAN_TXFQS_TFQPI_Pos (16U)
// The TX FIFO (one element) full flag, read by process_can before it writes the element: set while the bus is held busy
// or the element holds a frame the simulated bus has not taken yet (TXBAR set)
uint32_t sim_tx_full_mask(FDCAN_GlobalTypeDef *FDCANx);
#define FDCAN_TXFQS_TFQF (sim_tx_full_mask(FDCANx))
#define FDCAN_PSR_LEC_Pos (0U)
#define FDCAN_PSR_LEC (0x7UL << FDCAN_PSR_LEC_Pos)
#define FDCAN_PSR_EP_Pos (5U)
#define FDCAN_PSR_EP (1UL << FDCAN_PSR_EP_Pos)
#define FDCAN_PSR_EW_Pos (6U)
#define FDCAN_PSR_EW (1UL << FDCAN_PSR_EW_Pos)
#define FDCAN_PSR_BO_Pos (7U)
#define FDCAN_PSR_BO (1UL << FDCAN_PSR_BO_Pos)
#define FDCAN_PSR_DLEC_Pos (8U)
#define FDCAN_PSR_DLEC (0x7UL << FDCAN_PSR_DLEC_Pos)
#define FDCAN_ECR_TEC_Pos (0U)
#define FDCAN_ECR_TEC (0xFFUL << FDCAN_ECR_TEC_Pos)
#define FDCAN_ECR_REC_Pos (8U)
#define FDCAN_ECR_REC (0x7FUL << FDCAN_ECR_REC_Pos)

// The RX FIFO 0 fill level. can_rx loops while it is non-zero and acknowledges each element by writing RXF0A; a
// plain struct cannot react to that write, so the fill level mask (read once per loop) takes the acknowledgement first.
uint32_t sim_rx_fill_mask(FDCAN_GlobalTypeDef *FDCANx);
#define FDCAN_RXF0S_F0FL (sim_rx_fill_mask(FDCANx))

typedef enum {
  FDCAN1_IT0_IRQn = 19, FDCAN2_IT0_IRQn = 20, FDCAN1_IT1_IRQn = 21, FDCAN2_IT1_IRQn = 22,
  FDCAN3_IT0_IRQn = 159, FDCAN3_IT1_IRQn = 160,
} sim_irqn;
#define CAN_INTERRUPT_RATE 16000U

typedef struct harness_configuration harness_configuration;
void refresh_can_tx_slots_available(void);
uint32_t sim_spi_resumes = 0U;
uint32_t sim_usb_resumes = 0U;
void can_tx_comms_resume_usb(void) { sim_usb_resumes += 1U; }
void can_tx_comms_resume_spi(void) { sim_spi_resumes += 1U; }

#include "health.h"
#include "sys/faults.h"
#include "libc.h"
#include "boards/board_declarations.h"
#include "opendbc/safety/safety.h"
#include "main_definitions.h"
#include "drivers/can_common.h"

// what drivers.h declares for the H7 only (#ifdef STM32H7; this build leaves STM32H7 unset, so the queues are ordinary
// arrays instead of H7 memory sections)
typedef struct {
  volatile uint32_t header[2];
  volatile uint32_t data_word[CANPACKET_DATA_SIZE_MAX/4U];
} canfd_fifo;
extern FDCAN_GlobalTypeDef *cans[PANDA_CAN_CNT];
#define CAN_ACK_ERROR 3U
void can_clear_send(FDCAN_GlobalTypeDef *FDCANx, uint8_t can_number);
void update_can_health_pkt(uint8_t can_number, uint32_t ir_reg);
void process_can(uint8_t can_number);
void can_rx(uint8_t can_number);
bool can_init(uint8_t can_number);

// the H7 message RAM layout (element counts and sizes), at a simulated base address below 4 GB: fdcan.h keeps
// message RAM addresses in uint32_t
#include "stm32h7/llfdcan_declarations.h"
#undef FDCAN_START_ADDRESS
uint32_t sim_ram_base = 0U;
#define FDCAN_START_ADDRESS sim_ram_base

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
bool llcan_set_speed(FDCAN_GlobalTypeDef *FDCANx, uint32_t speed, uint32_t data_speed, bool non_iso, bool loopback, bool silent) {
  (void)FDCANx; (void)speed; (void)data_speed; (void)non_iso; (void)loopback; (void)silent;
  return true;
}
bool llcan_init(FDCAN_GlobalTypeDef *FDCANx) { (void)FDCANx; return true; }
void llcan_clear_send(FDCAN_GlobalTypeDef *FDCANx) { (void)FDCANx; sim_resets += 1U; }

#include "drivers/fdcan.h"

can_ring *rx_q = &can_rx_q;
can_ring *tx1_q = &can_tx1_q;
can_ring *tx2_q = &can_tx2_q;
can_ring *tx3_q = &can_tx3_q;

#include "comms_definitions.h"
#include "can_comms.h"

// ---- the simulation

// RX FIFO 0 contents per FDCAN: elements put in by sim_rx and not yet acknowledged
static uint32_t sim_rx_put[3];
static uint32_t sim_rx_count[3];
#define SIM_RXF0A_NONE 0xFFFFFFFFU
static bool sim_tx_held[3];
uint32_t sim_rx_ack_errors = 0U;  // acknowledgements (RXF0A) of another element than the oldest one

static uint32_t sim_can_number(const FDCAN_GlobalTypeDef *FDCANx) {
  return (uint32_t)(FDCANx - &sim_fdcan[0]);
}

static void sim_rx_status(uint32_t n) {
  uint32_t get = (sim_rx_put[n] + FDCAN_RX_FIFO_0_EL_CNT - sim_rx_count[n]) % FDCAN_RX_FIFO_0_EL_CNT;
  sim_fdcan[n].RXF0S = (sim_rx_count[n] & 0x7FU) | (get << FDCAN_RXF0S_F0GI_Pos);
}

uint32_t sim_rx_fill_mask(FDCAN_GlobalTypeDef *FDCANx) {
  uint32_t n = sim_can_number(FDCANx);
  if (FDCANx->RXF0A != SIM_RXF0A_NONE) {
    uint32_t get = (sim_rx_put[n] + FDCAN_RX_FIFO_0_EL_CNT - sim_rx_count[n]) % FDCAN_RX_FIFO_0_EL_CNT;
    if ((sim_rx_count[n] == 0U) || (FDCANx->RXF0A != get)) {
      sim_rx_ack_errors += 1U;
    }
    if (sim_rx_count[n] > 0U) {
      sim_rx_count[n] -= 1U;
    }
    FDCANx->RXF0A = SIM_RXF0A_NONE;
    sim_rx_status(n);
  }
  return (sim_rx_count[n] > 0U) ? 0x7FU : 0U;
}

// TXFQS always reads full with put index 0; the mask carries whether the element is taken, so the answer does not depend
// on which operand of process_can's test is read first
uint32_t sim_tx_full_mask(FDCAN_GlobalTypeDef *FDCANx) {
  uint32_t n = sim_can_number(FDCANx);
  bool full = sim_tx_held[n] || (FDCANx->TXBAR != 0U);
  return full ? (1UL << 21) : 0U;
}

// Set up the simulated message RAM and a reset driver state. Returns false if no memory below 4 GB was available.
bool sim_init(void) {
  if (sim_ram_base == 0U) {
    void *ram = mmap(NULL, 3U * FDCAN_OFFSET, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_32BIT, -1, 0);
    if ((ram == MAP_FAILED) || (((uintptr_t)ram + (3U * FDCAN_OFFSET)) > 0xFFFFFFFFU)) {
      return false;
    }
    sim_ram_base = (uint32_t)(uintptr_t)ram;
  }
  memset((void *)(uintptr_t)sim_ram_base, 0, 3U * FDCAN_OFFSET);
  for (uint32_t n = 0U; n < 3U; n++) {
    memset((void *)&sim_fdcan[n], 0, sizeof(sim_fdcan[n]));
    sim_fdcan[n].RXF0A = SIM_RXF0A_NONE;
    sim_fdcan[n].TXFQS = (1UL << 21);  // see sim_tx_full_mask: put index 0
    sim_rx_put[n] = 0U;
    sim_rx_count[n] = 0U;
    sim_tx_held[n] = false;
  }
  sim_rx_ack_errors = 0U;
  for (uint8_t i = 0U; i < PANDA_CAN_CNT; i++) {
    can_clear(can_queues[i]);
  }
  can_clear(&can_rx_q);
  tx_buffer_overflow = 0U;
  rx_buffer_overflow = 0U;
  safety_tx_blocked = 0U;
  sim_spi_resumes = 0U;
  return true;
}

// A frame arrives on FDCAN can_number (0 = bus 0, 2 = bus 2): it goes into RX FIFO 0; call can_rx to handle it
bool sim_rx(uint8_t can_number, uint32_t addr, bool extended, const uint8_t *data, uint8_t dlc) {
  if ((can_number >= 3U) || (sim_rx_count[can_number] >= FDCAN_RX_FIFO_0_EL_CNT)) {
    return false;
  }
  uint32_t base = sim_ram_base + (can_number * FDCAN_OFFSET);
  canfd_fifo *el = (canfd_fifo *)(uintptr_t)(base + (sim_rx_put[can_number] * FDCAN_RX_FIFO_0_EL_SIZE));
  el->header[0] = (extended ? (1UL << 30) : 0UL) | (extended ? addr : (addr << 18));
  el->header[1] = ((uint32_t)dlc << 16);
  uint8_t len = dlc_to_len[dlc];
  for (uint32_t w = 0U; w < 16U; w++) {
    uint8_t b[4] = {0U, 0U, 0U, 0U};
    for (uint32_t k = 0U; k < 4U; k++) {
      if (((w * 4U) + k) < len) {
        b[k] = data[(w * 4U) + k];
      }
    }
    el->data_word[w] = b[0] | ((uint32_t)b[1] << 8) | ((uint32_t)b[2] << 16) | ((uint32_t)b[3] << 24);
  }
  sim_rx_put[can_number] = (sim_rx_put[can_number] + 1U) % FDCAN_RX_FIFO_0_EL_CNT;
  sim_rx_count[can_number] += 1U;
  sim_rx_status(can_number);
  return true;
}

// The bus held busy (the CAN controller's one-element TX FIFO stays full, as while a frame waits for the bus) or free
void sim_tx_busy(uint8_t can_number, bool busy) {
  sim_tx_held[can_number] = busy;
}

// The frame process_can handed to the controller (TXBAR set), if any: copied out and the TX FIFO freed
bool sim_take_tx(uint8_t can_number, uint32_t *addr, bool *extended, uint8_t *dlc, uint8_t *data) {
  if (sim_fdcan[can_number].TXBAR == 0U) {
    return false;
  }
  uint32_t idx = 0U;  // the put index of a one-element FIFO
  uint32_t base = sim_ram_base + (can_number * FDCAN_OFFSET) + (FDCAN_RX_FIFO_0_EL_CNT * FDCAN_RX_FIFO_0_EL_SIZE);
  const canfd_fifo *el = (const canfd_fifo *)(uintptr_t)(base + (idx * FDCAN_TX_FIFO_EL_SIZE));
  *extended = ((el->header[0] >> 30) & 1U) != 0U;
  *addr = *extended ? (el->header[0] & 0x1FFFFFFFU) : ((el->header[0] >> 18) & 0x7FFU);
  *dlc = (uint8_t)((el->header[1] >> 16) & 0xFU);
  for (uint32_t i = 0U; i < 64U; i++) {
    data[i] = (uint8_t)(el->data_word[i / 4U] >> (8U * (i % 4U)));
  }
  sim_fdcan[can_number].TXBAR = 0U;
  return true;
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
