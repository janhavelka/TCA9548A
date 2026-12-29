/// @file Config.h
/// @brief Configuration structure for TCA9548A driver
#pragma once

#include <cstddef>
#include <cstdint>

#include "TCA9548A/CommandTable.h"
#include "TCA9548A/Status.h"

namespace TCA9548A {

/// Narrow outcomes permitted from transport callbacks.
///
/// Driver lifecycle or scheduling states such as NOT_INITIALIZED, BUSY, and
/// IN_PROGRESS cannot cross the transport boundary.
enum class TransportErr : uint8_t {
  OK = 0,    ///< Complete transaction, including STOP, succeeded
  NACK_ADDR, ///< Address phase was not acknowledged
  NACK_DATA, ///< Data phase was not acknowledged
  TIMEOUT,   ///< Attempt could not complete within its transport/owner deadline
  BUS,       ///< Arbitration, stuck-line, or controller/bus fault
  OTHER      ///< Truthful failure with no narrower exposed cause
};

/// Result returned by an injected I2C transport.
struct TransportStatus {
  TransportErr code = TransportErr::OK; ///< Narrow transport outcome
  int32_t detail = 0; ///< Optional backend-specific diagnostic value

  constexpr TransportStatus() = default;

  /// Construct an explicit transport result.
  /// @param error Narrow transport outcome.
  /// @param detailCode Optional backend-specific diagnostic value.
  constexpr TransportStatus(TransportErr error, int32_t detailCode)
      : code(error), detail(detailCode) {}

  /// Test whether the complete physical transaction succeeded.
  /// @return true only when code is TransportErr::OK.
  constexpr bool ok() const { return code == TransportErr::OK; }

  /// Create a successful transport result.
  /// @return Transport result with code OK and detail zero.
  static constexpr TransportStatus Ok() { return {}; }

  /// Create a failed transport result.
  /// @param error Narrow truthful failure code to store.
  /// @param detailCode Optional backend-specific diagnostic value.
  /// @return Transport result containing the supplied failure information.
  static constexpr TransportStatus Error(TransportErr error,
                                         int32_t detailCode = 0) {
    return TransportStatus{error, detailCode};
  }
};

/// I2C write callback signature.
///
/// This driver calls the callback with exactly one control byte. A successful
/// return MUST mean that the complete I2C transaction, including its
/// terminating STOP condition, has completed. The callback must return within
/// `timeoutMs` and must preserve the narrow outcome in TransportStatus (for
/// example address NACK, data NACK, timeout, or bus error). The driver never
/// retries a transfer. The controller/adapter must also enforce the I2C bus-free
/// time between STOP and the next START: at least 4.7 us in Standard-mode or
/// 1.3 us in Fast-mode (SCPS207H section 5.6). The driver adds no delay.
/// An owner may shorten timeoutMs to the remaining operation budget or return
/// TIMEOUT without I/O when that budget has expired. A completed but late
/// transfer must not be reported as OK; its hardware effect may be ambiguous.
/// @param addr      I2C device address (7-bit)
/// @param data      Pointer to data to write
/// @param len       Number of bytes to write
/// @param timeoutMs Maximum time to wait for completion
/// @param user      User context pointer passed through from Config
/// @return Narrow transport result
using I2cWriteFn = TransportStatus (*)(uint8_t addr, const uint8_t* data,
                                       size_t len, uint32_t timeoutMs,
                                       void* user);

/// I2C write-read callback signature.
///
/// The TCA9548A control-byte read is requested with `txData == nullptr`,
/// `txLen == 0`, and `rxLen == 1`; it is one read-only I2C transaction. A
/// successful return MUST mean that the controller NACKed the received byte
/// and the terminating STOP condition completed. The callback must return
/// within `timeoutMs` and preserve the narrow transport outcome in
/// TransportStatus. The driver never retries a transfer. As for I2cWriteFn,
/// the controller/adapter enforces the mode's STOP-to-next-START bus-free time.
/// The timeout clipping and owner-deadline rules of I2cWriteFn also apply.
/// @param addr      I2C device address (7-bit)
/// @param txData    Pointer to data to write (nullptr if txLen == 0)
/// @param txLen     Number of bytes to write (0 for read-only)
/// @param rxData    Pointer to buffer for read data
/// @param rxLen     Number of bytes to read
/// @param timeoutMs Maximum time to wait for completion
/// @param user      User context pointer passed through from Config
/// @return Narrow transport result
using I2cWriteReadFn = TransportStatus (*)(uint8_t addr,
                                           const uint8_t* txData, size_t txLen,
                                           uint8_t* rxData, size_t rxLen,
                                           uint32_t timeoutMs, void* user);

/// Optional hard-reset callback for the active-low RESET pin.
/// Hold RESET low for at least cmd::RESET_MIN_LOW_NS (6 ns), then release it.
/// The minimum recovery from release to START is 0 ns (SCPS207H section 5.7).
/// cmd::RESET_SDA_RELEASE_MAX_NS bounds the time from RESET assertion low to
/// SDA high only at `CL <= 100 pF` over the recommended free-air temperature
/// range (section 5.8, note 2). For other loads, establish board-specific timing.
/// Finish within timeoutMs and return OK only after RESET is complete and the
/// bus is ready for verification. Document the callback's finite execution bound.
/// hardReset() invokes it at most once and adds no delay or retry.
/// Return Err::TIMEOUT on expiry or Err::RESET_ERROR for other reset failures.
/// Any other non-OK code violates the callback contract and hardReset() maps it
/// to Err::INVALID_CONFIG with the original numeric Err value in Status::detail.
/// Valid TIMEOUT and RESET_ERROR results are returned unchanged, including the
/// callback's detail and static message.
/// @param timeoutMs Maximum time allowed for the complete RESET operation
/// @param user User context pointer (Config::resetUser)
/// @return Status indicating success or failure
using HardResetFn = Status (*)(uint32_t timeoutMs, void* user);

/// Optional millisecond timestamp callback used only for passive diagnostics.
/// It must advance monotonically modulo uint32_t wrap, be nonblocking and
/// bounded, and perform no bus I/O. It does not enforce transport deadlines.
/// @param user User context pointer passed through from Config
/// @return Current monotonic milliseconds
using NowMsFn = uint32_t (*)(void* user);

/// Configuration for TCA9548A driver.
///
/// begin() copies this value. The callback targets and context pointers named
/// by that copy are non-owning and must remain valid until end(). The
/// application owns bus configuration, serialization, locking, timeout
/// enforcement, retry, and recovery policy.
struct Config {
  // === I2C Transport (required) ===
  I2cWriteFn i2cWrite = nullptr;          ///< I2C write function pointer
  I2cWriteReadFn i2cWriteRead = nullptr;  ///< I2C write-read function pointer
  void* i2cUser = nullptr;                ///< Context for both transports

  // === Hardware RESET (optional) ===
  HardResetFn hardReset = nullptr;        ///< Active-low RESET pulse callback
  void* resetUser = nullptr;              ///< Context for hardReset

  // === Timing Hooks (optional) ===
  NowMsFn nowMs = nullptr;                ///< Monotonic millisecond source
  void* timeUser = nullptr;               ///< User context for timing hooks

  // === Device Settings ===
  uint8_t i2cAddress = cmd::DEFAULT_ADDRESS; ///< I2C address: 0x70-0x77

  /// Per-attempt transport budget in ms (1..60000), default 20 ms.
  /// The owner may impose a smaller cap or remaining operation deadline in
  /// its callbacks. This value is copied by begin(); it is not a live deadline.
  uint32_t i2cTimeoutMs = 20;

  /// RESET callback timeout in ms. begin() validates the 1..60000 range
  /// uniformly, including when hardReset is null and the value is unused.
  uint32_t resetTimeoutMs = 10;

  // === Passive Health Classification ===
  /// Consecutive failures at which state() reports OFFLINE (1..255). This
  /// diagnostic classification never prevents a transport operation.
  uint8_t offlineThreshold = 5;
};

} // namespace TCA9548A
