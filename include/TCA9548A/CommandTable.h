/// @file CommandTable.h
/// @brief Register addresses, bit masks, and constants for TCA9548A
#pragma once

#include <cstdint>
#include <cstddef>

namespace TCA9548A {
namespace cmd {

// ============================================================================
// I2C Addresses (7-bit)
// ============================================================================

/// Base I2C address (A2=A1=A0=GND)
static constexpr uint8_t I2C_ADDR_BASE = 0x70;

/// Default I2C address used by most breakouts (A2=A1=A0=GND)
static constexpr uint8_t DEFAULT_ADDRESS = I2C_ADDR_BASE;

/// I2C address with A2=L, A1=L, A0=L
static constexpr uint8_t I2C_ADDR_0x70 = 0x70;

/// I2C address with A2=L, A1=L, A0=H
static constexpr uint8_t I2C_ADDR_0x71 = 0x71;

/// I2C address with A2=L, A1=H, A0=L
static constexpr uint8_t I2C_ADDR_0x72 = 0x72;

/// I2C address with A2=L, A1=H, A0=H
static constexpr uint8_t I2C_ADDR_0x73 = 0x73;

/// I2C address with A2=H, A1=L, A0=L
static constexpr uint8_t I2C_ADDR_0x74 = 0x74;

/// I2C address with A2=H, A1=L, A0=H
static constexpr uint8_t I2C_ADDR_0x75 = 0x75;

/// I2C address with A2=H, A1=H, A0=L
static constexpr uint8_t I2C_ADDR_0x76 = 0x76;

/// I2C address with A2=H, A1=H, A0=H
static constexpr uint8_t I2C_ADDR_0x77 = 0x77;

/// Minimum valid I2C address
static constexpr uint8_t I2C_ADDR_MIN = 0x70;

/// Maximum valid I2C address
static constexpr uint8_t I2C_ADDR_MAX = 0x77;

/// Number of address combinations exposed by A2/A1/A0
static constexpr uint8_t NUM_ADDRESSES = 8;

/// Mask of the configurable address bits
static constexpr uint8_t ADDRESS_PIN_MASK = 0x07;

/// Return true when `address` is in the TCA9548A 7-bit address range.
/// @param address Candidate 7-bit I2C address.
/// @return true for addresses 0x70 through 0x77; otherwise false.
constexpr bool isValidAddress(uint8_t address) {
  return address >= I2C_ADDR_MIN && address <= I2C_ADDR_MAX;
}

/// Encode the datasheet A2/A1/A0 pin levels as a 7-bit I2C address.
/// @param a2 true when address pin A2 is tied high.
/// @param a1 true when address pin A1 is tied high.
/// @param a0 true when address pin A0 is tied high.
/// @return Encoded 7-bit address in the range 0x70 through 0x77.
constexpr uint8_t addressFromPins(bool a2, bool a1, bool a0) {
  return static_cast<uint8_t>(
      I2C_ADDR_BASE | (a2 ? 0x04U : 0x00U) | (a1 ? 0x02U : 0x00U) |
      (a0 ? 0x01U : 0x00U));
}

// ============================================================================
// Control Register (single 8-bit register, no register address byte)
// ============================================================================

/// Logical identifier only. The device has no register address: never send
/// this value on the bus before the control byte.
static constexpr uint8_t CONTROL_REG = 0x00;

/// Number of register-address bytes before control-register payload
static constexpr uint8_t CONTROL_REG_ADDR_BYTES = 0;

/// Channel 0 enable bit (SC0/SD0)
static constexpr uint8_t CH0 = 0x01;

/// Channel 1 enable bit (SC1/SD1)
static constexpr uint8_t CH1 = 0x02;

/// Channel 2 enable bit (SC2/SD2)
static constexpr uint8_t CH2 = 0x04;

/// Channel 3 enable bit (SC3/SD3)
static constexpr uint8_t CH3 = 0x08;

/// Channel 4 enable bit (SC4/SD4)
static constexpr uint8_t CH4 = 0x10;

/// Channel 5 enable bit (SC5/SD5)
static constexpr uint8_t CH5 = 0x20;

/// Channel 6 enable bit (SC6/SD6)
static constexpr uint8_t CH6 = 0x40;

/// Channel 7 enable bit (SC7/SD7)
static constexpr uint8_t CH7 = 0x80;

/// All channels enabled
static constexpr uint8_t ALL_CHANNELS = 0xFF;

/// No channels enabled (POR/RESET default)
static constexpr uint8_t NO_CHANNELS = 0x00;

/// Default control register value after POR or RESET
static constexpr uint8_t CONTROL_REG_DEFAULT = 0x00;

// ============================================================================
// Channel Count
// ============================================================================

/// Total number of downstream channels
static constexpr uint8_t NUM_CHANNELS = 8;

/// Lowest valid channel index
static constexpr uint8_t FIRST_CHANNEL = 0;

/// Highest valid channel index
static constexpr uint8_t LAST_CHANNEL = NUM_CHANNELS - 1;

/// Maximum distinct mux addresses simultaneously visible on a connected bus.
/// This is not a limit on driver objects or an isolated, cascaded mux tree.
static constexpr uint8_t MAX_DEVICES_PER_BUS = NUM_ADDRESSES;

// ============================================================================
// Data Lengths
// ============================================================================

/// Control register size in bytes
static constexpr size_t CONTROL_REG_LEN = 1;

// ============================================================================
// Bus / Reset Limits (datasheet-derived)
// ============================================================================

/// Standard-mode I2C maximum clock
static constexpr uint32_t I2C_STANDARD_MODE_HZ = 100000;

/// Fast-mode I2C maximum clock
static constexpr uint32_t I2C_FAST_MODE_HZ = 400000;

/// Maximum total bus capacitance per connected SDA/SCL line. Sum the upstream
/// bus and every simultaneously enabled downstream channel (SCPS207H 8.2.2).
static constexpr uint32_t MAX_BUS_CAPACITANCE_PF = 400;

/// Minimum RESET low pulse width
static constexpr uint32_t RESET_MIN_LOW_NS = 6;

/// RESET-to-next-START recovery time
static constexpr uint32_t RESET_RECOVERY_NS = 0;

/// Maximum time from RESET assertion low to SDA high at `CL <= 100 pF` over
/// the recommended free-air temperature range (SCPS207H section 5.8, note 2).
/// The separate 400 pF bus limit in section 5.6 does not extend this timing.
static constexpr uint32_t RESET_SDA_RELEASE_MAX_NS = 500;

} // namespace cmd
} // namespace TCA9548A
