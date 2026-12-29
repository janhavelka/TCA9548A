# Porting Guide

The driver is framework-neutral. It does not include Arduino, access `Wire`,
configure a controller, or call a framework clock or delay. The application
provides bounded transport callbacks and retains ownership of the bus.
Only a C++17 compiler and the standard fixed-width/size types are required.
Use the standalone CMake target or compile `src/TCA9548A.cpp` with `include/`
on the search path. Arduino and ESP-IDF are example adapter choices; neither
is required by the core. See [installation](../README.md#installation).

## Required Transport

Configure both callbacks:

```cpp
TCA9548A::TransportStatus write(
    uint8_t address, const uint8_t* data, size_t length,
    uint32_t timeoutMs, void* user);

TCA9548A::TransportStatus read(
    uint8_t address, const uint8_t* txData, size_t txLength,
    uint8_t* rxData, size_t rxLength, uint32_t timeoutMs, void* user);
```

The driver makes only these protocol requests:

- Write: configured address, non-null data, `length == 1`. Success must include
  the terminating STOP because channel changes take effect only after STOP.
- Read: configured address, `txData == nullptr`, `txLength == 0`, non-null
  receive buffer, `rxLength == 1`. This is a read-only transaction with no
  register-pointer phase, and it must be its own START-to-STOP transaction.
  Never implement it as a repeated-START read chained to a write: the mux then
  returns the new byte while its switches have not changed (TI SCPA063,
  section 4.1).

The controller terminates the single read byte with NACK, then STOP. It must
also enforce the bus-free interval from STOP to the next START: at least
4.7 us in Standard-mode or 1.3 us in Fast-mode (datasheet section 5.6). This
applies to immediate successive calls and downstream transfers after a mask
write. The core does not delay or configure controller timing.

Each callback must finish within `timeoutMs` and make at most one transfer
attempt. Return `OK` on success. On failure, preserve the most specific
outcome the backend reports (`NACK_ADDR`, `NACK_DATA`, `TIMEOUT`, `BUS` or
`OTHER`). The driver maps this result to public `Status` without retrying.
The synchronous driver cannot interrupt a backend that ignores its timeout.

On failure, `TransportStatus::detail` is an opaque signed backend diagnostic
preserved in the mapped public `Status::detail`. Successful callbacks produce
`Status::Ok()` with detail zero. Applications must branch on the typed error
code, not on `detail` or the human-readable `Status::msg`, unless a specific
adapter separately defines stable detail values.

The callback context is borrowed until `end()`. One external owner must lock or
serialize all access. Driver calls and callbacks are not thread-safe, reentrant,
or ISR-safe.

## Optional Hooks

`nowMs` is a bounded, nonblocking monotonic millisecond source used only for
passive diagnostic timestamps. Omitting it leaves those timestamps at zero.
An owner using a 64-bit uptime may return its low 32 bits here; wrapping
diagnostic timestamps are supported. Retain the full-width operation deadline
in the owner, independently of this hook.

`hardReset(resetTimeoutMs, resetUser)` is an optional callback that owns the
active-low GPIO pulse. Hold RESET low for at least 6 ns, then release it.
Minimum recovery from release to START is 0 ns (TI SCPS207H section 5.7).
The 500 ns maximum runs from RESET assertion low to SDA high at `CL <= 100 pF`
over the recommended free-air temperature range (section 5.8, note 2).
The separate 400 pF limit per connected bus line (section 5.6) does not
extend that timing.

Allow the full propagation time measured from assertion, including time
already spent holding RESET low. For other loads, establish the timing
on the actual board. Finish within `resetTimeoutMs` and return success only
after RESET is complete and the bus is ready. Return `Err::TIMEOUT` on expiry
or `Err::RESET_ERROR` for another GPIO/reset failure. On a bound driver,
`hardReset()` returns `UNSUPPORTED` if the callback is absent. Otherwise it
invokes the callback once. On success it reads the control byte once and
requires exact zero. The library never restores the previous mask.

Both examples request a 1 µs low pulse. Their callbacks reject a zero
timeout but do not measure elapsed time or sample SDA. Validate the timing
and bus readiness on the intended board before relying on these adapters.

## Owner Integration Pattern

Ordinary public hardware operations are synchronous and perform at most one
transport callback. A simple application may select a route, perform its
downstream transfer, and restore its idle mask in one synchronous sequence.
Serialize the entire sequence against any other caller of the bus. Check
each result, including cleanup. The library requires a bounded timeout for
each callback and leaves the scheduling policy to the application.

An application with a cooperative scheduler may instead stage a routed
operation across polls. One simple policy retains exclusive route ownership
throughout:

1. write the required TCA9548A mask;
2. on a later owner poll, advance the downstream device operation;
3. after success, failure, cancellation, or timeout, write the reviewed idle
   mask, commonly all-off;
4. if cleanup is ambiguous, invalidate the library observation and reconcile by
   readback or board-level recovery.

An owner may also release the bus during a downstream device's bus-silent
conversion or programming wait, when that device's contract permits it. Keep
the operation's identity, deadline, and device state while parked. Re-establish
the required route, with readback when the owner requires verification, before
each continuation. Serialize route setup and its dependent downstream transfer
against other callers; a saved mask alone does not reserve the route.

The library has no queue, worker, retries, deadlines above the per-transfer
timeout, cancellation, or result identity. Those remain owner policy. External
controller recovery, POR, power cycling, and GPIO RESET must call
`invalidateChannelMask()` unless a subsequent library read already observed the
hardware state.

For a dedicated sole I2C task, store the driver and callback context inside the
owner and call the synchronous primitives only from that task. Queue application
intent to the owner; do not call the same driver instance from producers. The
owner must prevent callback re-entry, may split route selection, downstream
work, and route restoration across separate polls, and retains the end-to-end
deadline and cancellation identity across those calls. The driver adds no task,
lock, queue, route lease, or bus-recovery policy of its own.

The maintained Arduino and native ESP-IDF CLIs are direct-owner bring-up
examples: while a command runs, that example owns the controller and no second
caller accesses it. In a production system with an existing sole I2C task, CLI
handlers must enqueue bounded intent to that owner and consume copied results;
they must not call this driver or the controller from the console task.

## Integrating A Bounded Bus Owner

The default `Config::i2cTimeoutMs` is 20 ms. Both maintained examples use that
same default. This is a per-transfer upper budget, not a target duration or a
whole-operation deadline. Explicit settings from 1 to 60000 ms remain valid
for other transports. An owner's stricter cap must still be enforced even if
the application supplies a larger library setting.

### Deferred initialization

If setup must be bus-silent, store the callbacks and `Config` in the owner.
Call `begin(config)` once the controller is ready. On an unbound driver,
`begin()` validates the configuration, binds and reads the control byte once.

Check `isBound()` after a failed `begin()`. Invalid configuration prevents
binding and I2C. A failed presence read retains the binding with health
`UNINIT`. A successful raw `probe()` leaves that state unchanged. If the
owner permits further I/O, a later `readChannelMask()` can establish `READY`.
Both example owners require a restart after a receive fault. Calling
`begin()` on any bound instance returns `BUSY` and preserves its existing
configuration and state.

Do not treat a successful presence read as all-off. An MCU-only reboot may
leave the mux powered with an old route. Before normal downstream traffic,
schedule `disableAll()` and, when verified isolation is required, a separate
`readChannelMask()` that must return zero. Each is one transfer; each may fail.

### Callback bridge and deadlines

Map the two callbacks directly to the owner's existing single-transfer path:

| Driver callback | Write bytes | Read bytes | Successful owner evidence |
| --- | ---: | ---: | --- |
| `i2cWrite` | 1 | 0 | exactly one written byte, completed STOP, committed write if the backend reports write effects |
| `i2cWriteRead` | 0, null pointer | 1 | exactly one received byte and completed NACK/STOP |

Selector callbacks must use the owner's private physical-transfer path. Calling
the routed dispatcher from a selector callback can recursively select the same
mux. Perform route setup before invoking a downstream driver's callback, so
that callback still represents only its own single transfer.

An address-only probe does not replace the read. Do not synthesize a register
pointer or combine mux selection and a downstream transaction. If the owner
requires a registered device identity, pass the configured mux identity through
that owner; do not bypass its admission checks to reach the controller.

For each attempt, the owner/adapter must:

1. Check cancellation and deadline expiry before calling the driver. In the
   callback, check the deadline again before any physical transfer.
2. Compute `min(callback timeout, owner per-call cap, remaining operation time)`.
   Keep deadline arithmetic in the owner's 64-bit time domain; narrow only the
   resulting bounded duration. Preserve the owner's wrap-safe comparisons.
   Refuse an expired budget rather than extending it or passing zero to an SDK.
3. Perform one attempt and retain the complete owner result, including byte
   counts, completion time, backend detail, and any write-effect evidence.
4. Preserve an actual transfer failure. For an otherwise successful transfer,
   reject short counts, missing completion evidence, or completion at/after the
   operation deadline. A late write can have reached the chip: return TIMEOUT
   and retain its effect in the owner rather than turning it into success.

Map a phase-unknown NACK to `TransportErr::OTHER`; zero reported written bytes
does not prove an address NACK. Preserve narrower errors only when the backend
actually distinguishes them. The driver intentionally retains only its narrow
status and an opaque detail; it invalidates mask evidence on any callback
failure and does not retry. A callback rejected before physical I/O still
reports a transport failure to the driver, so avoid calling it for work the
owner already knows is expired or cancelled.

### Routing, cleanup, and reset steps

The application retains each downstream device's mux address/channel mapping.
Select the route before its first probe or transfer and prevent other callers
from changing it through the dependent downstream step. Repeat route setup
before resuming any operation that released the bus during a device wait.
Selection, target work, idle-mask cleanup, and optional verification can each
occupy separate owner steps. The existing primitives suffice; no chip-specific
scheduler is needed inside the library.

After timeout or cancellation, the original operation deadline may be unusable
for cleanup. Keep downstream access blocked and schedule cleanup with its own
explicit finite maintenance budget. Do not silently renew the failed operation
or publish cleanup success merely because it was attempted. A failed all-off
write leaves the route unknown; reconcile by readback, bounded recovery, or
external RESET before admitting further downstream traffic. Retain the original
operation error separately from any cleanup error.

`hardReset()` can take two steps in one call. The default budgets are 10 ms
for the RESET callback and 20 ms for the verification read on success. For an
owner that cannot admit that combined call, invalidate mask evidence **before**
attempting an externally controlled RESET pulse, then read the mask on a later
step and check for zero. GPIO failure or a nonzero read is an error. Controller
recovery also invalidates route evidence; mux RESET does not itself recreate
the controller. `end()` is bus-silent and never substitutes for cleanup.

The native driver suite exercises deadline clipping, deferred initialization,
late completion, and separately budgeted cleanup using a scripted owner. These
tests establish software behavior; they do not measure a real controller's
wall-clock bound or validate a product's routing implementation.

## ESP-IDF Adapter Shape

The [native example](../examples/espidf_basic/README.md) targets ESP-IDF
5.4/5.5. It registers the device outside the timed callbacks and passes the
requested timeout to `i2c_master_transmit()` for writes and
`i2c_master_receive()` for reads. For these SDK calls, `ESP_OK` maps to
`TransportErr::OK`, `ESP_ERR_TIMEOUT` to `TIMEOUT` and other errors to `OTHER`.
The original error is retained in `TransportStatus::detail`. The adapter
does not infer which byte was NACKed.

Address-only probes are separate CLI operations. The native owner maps
`ESP_ERR_NOT_FOUND` from `i2c_master_probe()` to `Err::I2C_NACK_ADDR`.
The driver's `probe()` instead uses the control-byte read callback.

## Arduino Adapter Shape

The example adapter under `examples/common/I2cTransport.h` configures `Wire`
outside the library. Its serialized callback applies the supplied timeout to
the bus before each attempt. `endTransmission(true)` supplies the required STOP
and its result is mapped to `TransportStatus`. A production owner that cannot
set a per-attempt timeout must configure its bus-level timeout no larger than
`Config::i2cTimeoutMs` and the owner's cap. If the remaining operation budget
is shorter than that fixed timeout, refuse the attempt.
`TwoWire::requestFrom()` exposes only the received length, so this adapter maps
zero or short reads to `OTHER`; it does not invent a read-side NACK, timeout, or
bus cause that the API did not provide.

In [Arduino-ESP32 3.3.11](https://github.com/espressif/arduino-esp32/blob/3.3.11/libraries/Wire/src/Wire.cpp#L421-L452),
`endTransmission()` returns `2` for both `ESP_FAIL` and `ESP_ERR_NOT_FOUND`.
For control writes, the adapter preserves this as `OTHER` with detail `2`.
It maps code `5` to `TIMEOUT` and code `3`, if exposed, to `NACK_DATA`.
The separate CLI address-only probe treats `2` as an address NACK.
The Wire adapter rejects out-of-range timeouts before converting to its
16-bit setting. Both adapters reject combined transmit/receive requests.

## Backend Fault And Timing Limits

The pinned ESP-IDF 5.5.5 driver can retain receive state after a failed read
and expose stale descriptor indices to a later address probe. Both bring-up
owners here latch a receive fault and refuse further controller calls
until MCU restart. `cfg` reports this state. Driver `end()`/`begin()` and mux
RESET alone do not clear it. This is example-owner policy, not a new core
health gate or hidden retry. Production recovery should recreate the native
controller explicitly, preserve cleanup failures, and invalidate route state.
See the [pinned SDK implementation](https://github.com/espressif/esp-idf/blob/v5.5.5/components/esp_driver_i2c/i2c_master.c).

`i2c_master_probe()` sets 100 kHz independently of registered-device speed in
[ESP-IDF 5.4.4](https://github.com/espressif/esp-idf/blob/v5.4.4/components/esp_driver_i2c/i2c_master.c#L1216-L1221)
and [5.5.5](https://github.com/espressif/esp-idf/blob/v5.5.5/components/esp_driver_i2c/i2c_master.c#L1287-L1292).
The [Arduino Wire backend](https://github.com/espressif/arduino-esp32/blob/3.3.11/cores/esp32/esp32-hal-i2c-ng.c#L242-L255)
also uses it for address-only writes. Scan-based checks therefore test
reachability at 100 kHz. Control reads and writes use the configured clock.
Qualifying downstream payload transfers at 400 kHz requires the target
driver and a scope or logic analyzer.

Both examples assume sole ownership. The
[Wire backend](https://github.com/espressif/arduino-esp32/blob/3.3.11/cores/esp32/esp32-hal-i2c-ng.c#L221-L256)
can wait indefinitely for a mutex and creates device handles on demand.
The [ESP-IDF synchronous path](https://github.com/espressif/esp-idf/blob/v5.5.5/components/esp_driver_i2c/i2c_master.c#L947-L976)
can spend a timeout waiting for the bus lock before starting the transfer
with the same timeout. Passing the requested timeout to the SDK alone
cannot guarantee the complete callback deadline. Prevent contention,
register handles during setup where possible, account for tick rounding
and scheduling, and verify the worst-case duration under faults.

## Verification

Run the repository checks listed in [CONTRIBUTING.md](../CONTRIBUTING.md) for
every maintained adapter. Also verify the exact address, lengths, data byte,
timeout propagation, STOP completion, distinct error mapping, failed-write
observation invalidation, and that no framework include enters `src/` or the
public headers. Run `doxygen Doxyfile` after changing a public declaration;
undocumented public API and incomplete parameter/return documentation fail the
documentation build.

## Example CLI integration

`examples/common/Tca9548aCli.h/.cpp` is framework-neutral example glue, shared
by the Arduino and native IDF front ends and tested with the real core. Its
platform callbacks provide console queueing and loss statistics, time, bus metadata,
address-only probes and retargeting, and physical transfer counters. They
belong to one serialized application task. The CLI owns diagnostic scheduling;
the chip driver remains managed synchronous with a no-op `tick()`.
`ConsoleOutput.h` supplies the examples' fixed 8 KiB output queue. Each adapter
offers at most 64 bytes per loop to its backend. Unsent bytes stay queued
after a partial send. The queue reports overflow and saturates its counters.
The portable driver has no USB or queue dependency.

If the application already owns the bus, scheduler and console, link only the
portable core and keep that ownership. Copying either example's bus setup
would create a second controller owner.
The [CLI guide](CLI.md) documents the example callbacks' observable behavior,
USB limits, and the distinction between physical counters and passive health.
