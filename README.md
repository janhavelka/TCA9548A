# TCA9548A I2C switch driver

A C++17 driver for the TI TCA9548A eight-channel I2C switch. Select a single
channel, write any combination of channels, read the control byte or disable
all routes. The application owns the I2C controller, GPIO, timeouts and
recovery policy. The driver needs no Arduino, ESP-IDF or RTOS headers and
allocates no heap memory.

**This page describes the development branch.** The latest published
[v1.1.0 release](https://github.com/janhavelka/TCA9548A/releases/tag/v1.1.0)
uses a 50 ms default I2C timeout. The 20 ms default, standalone CMake target,
shared diagnostic CLI and expanded hardware-in-the-loop (HIL) runner are
[unreleased](CHANGELOG.md#unreleased). Check the commit as well as the version
number when comparing builds.

## Installation

For production, resolve the annotated release tag and compare the peeled
commit with the release evidence. Pin the full commit SHA in the product.

```sh
git ls-remote --tags https://github.com/janhavelka/TCA9548A.git 'refs/tags/v1.1.0^{}'
```

The corresponding PlatformIO dependency for **v1.1.0** is

```ini
lib_deps =
  https://github.com/janhavelka/TCA9548A.git#8b8cba8c2f63402e4449504ee1aa586634246f25
```

Select C++17 or later in your application. The tagged PlatformIO metadata
lists Arduino and ESP-IDF on Espressif 32. The development package permits
other frameworks and platforms. Each port needs a suitable transport.

- **Manual build** — Compile `src/TCA9548A.cpp` and add `include/` to the include path.
- **ESP-IDF** — Use the repository root as a component. See the
  [native example](examples/espidf_basic/README.md) for SDK requirements.
- **Standalone CMake on the development branch** — Vendor the checkout at
  `external/TCA9548A` and link the exported target.

```cmake
add_subdirectory(external/TCA9548A)
target_link_libraries(your_application PRIVATE TCA9548A::TCA9548A)
```

## Quick start

Initialize the controller in your application. Pass its context and two
[transport callbacks](docs/PORTING.md#required-transport) to the driver.
Keep their contexts alive until `end()`.

```cpp
#include "TCA9548A/TCA9548A.h"

TCA9548A::TCA9548A mux;

TCA9548A::Status setupMux(TCA9548A::I2cWriteFn write,
                          TCA9548A::I2cWriteReadFn read,
                          void* bus) {
  TCA9548A::Config config;
  config.i2cWrite = write;
  config.i2cWriteRead = read;
  config.i2cUser = bus;
  config.i2cAddress = 0x70;
  config.i2cTimeoutMs = 20;
  return mux.begin(config);
}
```

Check the returned `Status`. On an unbound instance, `begin()` validates and
copies the configuration, then reads the control byte once. **It leaves the
current routing in place.** An MCU reboot can leave the switch powered and
a branch selected. If startup requires all channels off, call `disableAll()`
and check a separate `readChannelMask()` for zero.

The bus owner must serialize selection, downstream work and cleanup together.
The example returns the selection or target result and reports cleanup
separately. The application supplies a bounded `transferToTarget()`.

```cpp
TCA9548A::Status transferToTarget();

// The caller holds exclusive bus access throughout this sequence.
TCA9548A::Status useChannelZero(TCA9548A::Status& cleanup) {
  const auto selected = mux.selectChannel(TCA9548A::Channel::CH0);
  const auto result = selected.ok() ? transferToTarget() : selected;
  cleanup = mux.disableAll();
  return result;
}
```

Only use this cleanup policy when the owner permits a separate all-off
attempt after a failure. Check both results. A failed selection can still
have changed the hardware. If the controller is unusable, let the owner
recover it before further transfers. The [bounded owner example](docs/PORTING.md#integrating-a-bounded-bus-owner)
covers deadline checks, staged work and separately budgeted cleanup.

## Channel masks

Bit N connects channel N. The switch accepts all 256 masks. Before enabling
multiple channels, check every visible address, the combined pull-ups and
the total bus capacitance. Keep devices with identical addresses isolated.

```cpp
#include "TCA9548A/TCA9548A.h"

using TCA9548A::Channel;
using TCA9548A::ChannelMask;

constexpr auto one = ChannelMask::one(Channel::CH2);
constexpr auto several = ChannelMask::one(Channel::CH0).withEnabled(one);
static_assert(one.raw() == 0x04);
static_assert(several.raw() == 0x05);
static_assert(ChannelMask::fromRaw(0xA5).contains(Channel::CH7));
```

`ChannelMask` occupies one byte. `ChannelMask::one()` returns an empty mask
for an invalid channel. On a bound driver, `selectChannel()` rejects that
channel with `INVALID_PARAM` before I2C.

## Transport contract

The driver uses the strapped 7-bit address (`0x70`–`0x77`) and a single
control byte. There is **no register-address phase**. Never send the
compatibility constant `CONTROL_REG` as a pointer.

| Callback | Required transfer |
| --- | --- |
| `i2cWrite` | Send one mask byte and complete STOP. The switches change only after STOP. |
| `i2cWriteRead` | Read one byte with `txData == nullptr`, `txLen == 0` and `rxLen == 1`. End with controller NACK and STOP. |

Use separate transactions for selection and subsequent access. A repeated
START can return the new byte before the switches change. The controller
must supply the STOP-to-START interval of at least 4.7 µs in Standard-mode
or 1.3 µs in Fast-mode. See [hardware notes](docs/HARDWARE_NOTES.md).

Each callback must finish within its supplied timeout and make at most one
physical attempt. The synchronous driver cannot interrupt a late backend.
The development defaults are 20 ms per I2C callback and 10 ms for the
optional RESET callback. Both settings must be in 1–60000 ms even if RESET
is disabled. The driver adds no delays or retries. Use one serialized owner
and keep calls out of ISRs and callbacks into the same driver.

## Operations and failure handling

| Operation | Effect and bound |
| --- | --- |
| `begin(config)` | One tracked read after binding. A failed read leaves the binding in place. A second `begin()` while bound returns `BUSY`. |
| `selectChannel()`, `writeChannelMask()` | One write of a one-hot or complete mask. |
| `readChannelMask(out)` | One tracked read. Failure leaves `out` unchanged. |
| `probe()` | One diagnostic read. Updates mask evidence without changing health. A response cannot establish chip identity. |
| `disableAll()`, `recover()` | One tracked `0x00` write. Neither verifies the result, resets the controller nor restores a route. |
| `hardReset()` | One optional GPIO callback followed on success by one tracked read. Requires exactly `0x00`. The two default budgets total 30 ms. |
| `tick(nowMs)`, `end()` | `tick()` has no work. `end()` unbinds without I2C. Disable and verify first if shutdown requires isolation. |

Use `Status::code` for decisions. `detail` carries backend diagnostics on
transport failures. `msg` is a static diagnostic string. The driver maps
address NACK, data NACK, timeout, bus and other transport failures to
`I2C_NACK_ADDR`, `I2C_NACK_DATA`, `I2C_TIMEOUT`, `I2C_BUS` and `I2C_ERROR`
respectively. The example Wire adapter reports an ambiguous write result
of 2 as `OTHER` with detail 2. A short read also maps to `OTHER`.
See [backend limits](docs/PORTING.md#backend-fault-and-timing-limits).

A bound driver without a RESET callback returns `UNSUPPORTED` for
`hardReset()`. The callback may return `OK`, `TIMEOUT` or `RESET_ERROR`.
Other codes produce `INVALID_CONFIG` with the original code in `detail`.
A successful read of a nonzero byte returns `RESET_STATE_MISMATCH` with
that byte in `detail`. The driver never reconnects a previous route.

### Mask evidence and health

`channelMaskObservation()` distinguishes `UNKNOWN`, `WRITE_COMPLETED` and
`READBACK_OBSERVED`. Only the last is `verified()`. A failed transfer,
including a failed `probe()`, invalidates the observation. Call
`invalidateChannelMask()` after external RESET, power events or other
changes outside the driver. Readback alone cannot prove physical isolation.

Tracked failures count even before the first success, while state remains
`UNINIT`. A tracked success sets `READY` and clears consecutive failures.
Subsequent failures give `DEGRADED` until `offlineThreshold` is reached,
then `OFFLINE`. Neither state blocks I2C. The successful read in a RESET
mismatch leaves health `READY`. Lifetime success and failure counters
saturate and survive rebinding. Timestamps, last transport error and
consecutive failures belong to the current binding.

## Example firmware and validation

The Arduino example in `examples/01_basic_bringup_cli/` and the
[native ESP-IDF example](examples/espidf_basic/README.md) share one
[diagnostic CLI](docs/CLI.md). Both target ESP32-S2 and ESP32-S3. Configure
pins and pull-ups before use. The examples probe the address before binding,
then attempt an all-off write and verification once bound. Check the startup
result. A receive fault retires the example controller until MCU restart.

For Arduino, check [BoardConfig.h](examples/common/BoardConfig.h) before
building. The defaults are SDA on GPIO8, SCL on GPIO9, address `0x70` and
RESET disabled. On Windows, build from the repository root with
`.\scripts\pio.cmd run -e esp32s3dev` or `.\scripts\pio.cmd run -e esp32s2dev`.

Open the native USB console at 115200 baud with DTR on and RTS off. Wait for
the prompt after each command.

```text
version
cfg
health
detect
stats
help diagnostics
```

`detect` reports ACK candidates in the current routing. `stats` shows the
current or last diagnostic session. See the [CLI guide](docs/CLI.md) for
retargeting, mask tests, cancellation and USB endurance checks.

The host runner needs Python 3.10 or later. These checks use the standard
library and never open a port.

```sh
python tools/tca9548a_hil.py --parser-self-test
python tools/tca9548a_hil.py --dry-run
```

For live testing, install `pyserial` and follow the
[fixture procedure](docs/VALIDATION_STATUS.md#live-hil-procedure).
The default run requires a configured, wired RESET and a fixture safe for
the simultaneous masks. `--output-dir` saves a unique evidence bundle.
Use `--report` or `--transcript` for individual files instead.
`--allow-not-run` only relaxes the exit rule for `NOT_RUN` rows.
Serial setup failures, `FAIL` and `UNKNOWN` still fail. Neither that flag
nor `--skip-reset` qualifies hardware.

## Reference

- [Public API](include/TCA9548A/TCA9548A.h) and [callback contracts](include/TCA9548A/Config.h)
- [Feature matrix](docs/FEATURE_MATRIX.md) and [validation status](docs/VALIDATION_STATUS.md)
- [Contributing and local checks](CONTRIBUTING.md) and [security policy](SECURITY.md)
- [Changelog](CHANGELOG.md) and [MIT license](LICENSE)

`library.json` supplies the version for `Version.h`, Doxygen and
`idf_component.yml`. Use `scripts/generate_version.py` to update them.
Published 1.x helpers and aliases remain supported.
